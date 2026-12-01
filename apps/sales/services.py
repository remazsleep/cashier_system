from decimal import Decimal, InvalidOperation
import uuid

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.cashier.services import CartCalculationError, evaluate_pos_cart
from apps.core.utils import quantize_money
from apps.customers.models import Customer
from apps.inventory.models import MovementType
from apps.inventory.services import StockMovementError, record_stock_movement
from apps.products.models import Product
from apps.sales.models import Payment, PaymentMethod, Sale, SaleItem, SaleStatus


class CheckoutError(ValueError):
    """Raised when POS checkout validation or transactional execution fails."""


def _generate_invoice_number():
    today_str = timezone.localdate().strftime("%Y%m%d")
    prefix = f"INV-{today_str}-"
    last_sale = (
        Sale.objects.filter(invoice_number__startswith=prefix)
        .order_by("-invoice_number")
        .first()
    )
    next_seq = 1
    if last_sale:
        tail = last_sale.invoice_number.replace(prefix, "", 1)
        if tail.isdigit():
            next_seq = int(tail) + 1
    return f"{prefix}{next_seq:05d}"


def _parse_payments(payments_payload):
    if not isinstance(payments_payload, list) or len(payments_payload) == 0:
        raise CheckoutError("At least one payment entry is required.")

    valid_methods = {choice[0] for choice in PaymentMethod.choices}
    parsed = []
    total_paid = Decimal("0.00")

    for entry in payments_payload:
        method = (entry.get("method") or "").strip()
        if method not in valid_methods:
            raise CheckoutError(f"Unsupported payment method: '{method}'.")

        raw_amount = entry.get("amount")
        try:
            amount = quantize_money(Decimal(str(raw_amount).strip()))
        except (InvalidOperation, AttributeError, ValueError) as exc:
            raise CheckoutError(f"Invalid payment amount: {raw_amount}") from exc

        if amount <= Decimal("0.00"):
            raise CheckoutError("Each payment line amount must be greater than zero.")

        parsed.append(
            {
                "method": method,
                "amount": amount,
                "reference": (entry.get("reference") or "").strip(),
            }
        )
        total_paid = quantize_money(total_paid + amount)

    return parsed, total_paid


def process_pos_checkout(
    *,
    items_payload,
    payments_payload,
    order_discount_raw=Decimal("0.00"),
    customer_id=None,
    cashier=None,
    checkout_token=None,
    notes="",
):
    """
    Atomically validates cart & payments, locks product rows, deducts stock via
    `record_stock_movement`, creates `Sale`, `SaleItem`, and `Payment` records,
    and updates `Customer` purchase count and lifetime spending.
    Returns `(sale, created)`.
    """
    if cashier is None or not getattr(cashier, "is_authenticated", False):
        raise CheckoutError("An authenticated cashier is required to complete a sale.")

    token = (str(checkout_token).strip() if checkout_token else "") or str(uuid.uuid4())
    existing_sale = Sale.objects.filter(checkout_token=token).first()
    if existing_sale is not None:
        return existing_sale, False

    if not items_payload:
        raise CheckoutError("Cannot complete checkout with an empty cart.")

    parsed_payments, total_paid = _parse_payments(payments_payload)

    try:
        summary = evaluate_pos_cart(
            items_payload=items_payload,
            order_discount_raw=order_discount_raw,
            user=cashier,
        )
    except CartCalculationError as exc:
        raise CheckoutError(str(exc)) from exc

    grand_total = summary["grand_total"]
    if total_paid < grand_total:
        missing = quantize_money(grand_total - total_paid)
        raise CheckoutError(
            f"Insufficient payment: tendered {total_paid:.2f}, total due {grand_total:.2f} "
            f"(short by {missing:.2f})."
        )

    change_amount = quantize_money(total_paid - grand_total)

    try:
        with transaction.atomic():
            # Re-check idempotency inside transaction
            already = Sale.objects.select_for_update().filter(checkout_token=token).first()
            if already is not None:
                return already, False

            customer_obj = None
            if customer_id not in (None, "", "None"):
                try:
                    cid = int(customer_id)
                except (TypeError, ValueError) as exc:
                    raise CheckoutError("Invalid customer selection.") from exc
                customer_obj = Customer.objects.select_for_update().filter(pk=cid, is_active=True).first()
                if customer_obj is None:
                    raise CheckoutError("Selected customer was not found or is inactive.")

            # Lock all involved products in deterministic primary-key order to prevent deadlocks
            sorted_lines = sorted(summary["lines"], key=lambda item: item["product_id"])
            locked_products = {
                p.pk: p
                for p in Product.objects.select_for_update().filter(
                    pk__in=[line["product_id"] for line in sorted_lines]
                )
            }

            invoice_no = _generate_invoice_number()
            sale = Sale.objects.create(
                invoice_number=invoice_no,
                checkout_token=token,
                customer=customer_obj,
                cashier=cashier,
                subtotal=summary["subtotal"],
                discount_amount=summary["total_discount"],
                tax_amount=summary["tax_total"],
                grand_total=grand_total,
                paid_amount=total_paid,
                change_amount=change_amount,
                status=SaleStatus.COMPLETED,
                notes=(notes or "").strip(),
            )

            for line in summary["lines"]:
                locked_prod = locked_products.get(line["product_id"])
                if locked_prod is None:
                    raise CheckoutError(f"Product {line['sku']} no longer exists.")

                SaleItem.objects.create(
                    sale=sale,
                    product=locked_prod,
                    product_name_snapshot=line["product_name"],
                    sku_snapshot=line["sku"],
                    quantity=line["quantity"],
                    unit_price=line["unit_price"],
                    unit_cost=line["unit_cost"],
                    discount_amount=line["total_discount"],
                    tax_rate=line["tax_rate"],
                    tax_amount=line["tax_amount"],
                    line_total=line["line_total"],
                )

                try:
                    record_stock_movement(
                        product=locked_prod,
                        movement_type=MovementType.SALE,
                        quantity_input=line["quantity"],
                        user=cashier,
                        reference=sale.invoice_number,
                        notes=f"POS sale {sale.invoice_number}",
                    )
                except StockMovementError as exc:
                    raise CheckoutError(str(exc)) from exc

            for pay in parsed_payments:
                Payment.objects.create(
                    sale=sale,
                    method=pay["method"],
                    amount=pay["amount"],
                    reference=pay["reference"],
                )

            if customer_obj is not None:
                Customer.objects.filter(pk=customer_obj.pk).update(
                    total_purchases=F("total_purchases") + 1,
                    total_spending=F("total_spending") + grand_total,
                )

            return sale, True

    except IntegrityError as exc:
        existing = Sale.objects.filter(checkout_token=token).first()
        if existing is not None:
            return existing, False
        raise CheckoutError("Could not finalize sale due to a database conflict.") from exc