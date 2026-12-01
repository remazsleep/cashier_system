from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounts.permissions import user_has_custom_perm
from apps.core.models import SystemSetting
from apps.core.utils import quantize_money
from apps.inventory.models import (
    MovementType,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseStatus,
    StockMovement,
)
from apps.products.models import Product


class StockMovementError(ValueError):
    """Raised when an invalid or unauthorized stock operation is attempted."""


def _can_go_negative(user):
    setting = SystemSetting.get_solo()
    if not setting.allow_negative_stock:
        return False
    if user is None:
        return False
    return user_has_custom_perm(user, "allow_negative_stock")


def record_stock_movement(
    *,
    product,
    movement_type,
    quantity_input,
    user=None,
    reference="",
    notes="",
    update_unit_cost=None,
):
    """
    Atomically locks `product`, computes new stock level, enforces non-negative
    stock unless explicitly permitted, updates `product.current_stock`, and writes
    a `StockMovement` record.

    - For `stock_in` and `purchase`: `quantity_input` must be positive (`> 0`).
    - For `stock_out` and `sale`: `quantity_input` must be positive (`> 0`).
    - For `adjustment` and `refund`: `quantity_input` can be positive or negative (`!= 0`).
    """
    try:
        raw_qty = int(quantity_input)
    except (TypeError, ValueError) as exc:
        raise StockMovementError("Quantity must be a whole number.") from exc

    if raw_qty == 0:
        raise StockMovementError("Quantity cannot be zero.")

    if movement_type in {MovementType.STOCK_IN, MovementType.PURCHASE}:
        if raw_qty < 0:
            raise StockMovementError("Quantity must be greater than zero for incoming stock.")
        delta = raw_qty
    elif movement_type in {MovementType.STOCK_OUT, MovementType.SALE}:
        if raw_qty < 0:
            raise StockMovementError("Enter a positive quantity to deduct stock.")
        delta = -raw_qty
    elif movement_type in {MovementType.ADJUSTMENT, MovementType.REFUND}:
        delta = raw_qty
    else:
        raise StockMovementError(f"Unsupported movement type: {movement_type}")

    with transaction.atomic():
        locked_product = Product.objects.select_for_update().get(pk=product.pk)
        previous_qty = locked_product.current_stock
        new_qty = previous_qty + delta

        if new_qty < 0 and not _can_go_negative(user):
            raise StockMovementError(
                f"Insufficient stock for {locked_product.sku}: available {previous_qty}, "
                f"requested change {delta:+d}."
            )

        locked_product.current_stock = new_qty
        update_fields = ["current_stock", "updated_at"]

        if update_unit_cost is not None:
            locked_product.cost_price = quantize_money(Decimal(str(update_unit_cost)))
            update_fields.append("cost_price")

        locked_product.save(update_fields=update_fields)

        movement = StockMovement.objects.create(
            product=locked_product,
            quantity=delta,
            movement_type=movement_type,
            previous_quantity=previous_qty,
            new_quantity=new_qty,
            reference=(reference or "").strip(),
            user=user if getattr(user, "is_authenticated", False) else None,
            notes=(notes or "").strip(),
        )
        return movement


def create_and_receive_purchase_order(
    *,
    reference_number,
    supplier_name,
    purchase_date,
    items_data,
    user=None,
    notes="",
):
    """
    Creates a received PurchaseOrder with line items and records a `purchase`
    StockMovement + cost update for each item atomically.
    `items_data` is a list of dicts: `{"product": Product, "quantity": int, "unit_cost": Decimal}`.
    """
    ref = (reference_number or "").strip().upper()
    supplier = (supplier_name or "").strip()
    if not ref:
        raise StockMovementError("Purchase reference number is required.")
    if not supplier:
        raise StockMovementError("Supplier name is required.")
    if not items_data:
        raise StockMovementError("At least one purchase item is required.")

    with transaction.atomic():
        if PurchaseOrder.objects.filter(reference_number__iexact=ref).exists():
            raise StockMovementError(f"Purchase order '{ref}' already exists.")

        po = PurchaseOrder.objects.create(
            reference_number=ref,
            supplier_name=supplier,
            purchase_date=purchase_date or timezone.localdate(),
            status=PurchaseStatus.RECEIVED,
            notes=(notes or "").strip(),
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )

        for entry in items_data:
            prod = entry["product"]
            qty = int(entry["quantity"])
            cost = quantize_money(Decimal(str(entry["unit_cost"])))
            if qty <= 0:
                raise StockMovementError(f"Invalid quantity for {prod.sku}.")

            PurchaseOrderItem.objects.create(
                purchase_order=po,
                product=prod,
                quantity=qty,
                unit_cost=cost,
            )

            record_stock_movement(
                product=prod,
                movement_type=MovementType.PURCHASE,
                quantity_input=qty,
                user=user,
                reference=po.reference_number,
                notes=f"Purchase from {po.supplier_name}",
                update_unit_cost=cost,
            )

        return po