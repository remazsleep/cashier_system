from decimal import Decimal, InvalidOperation

from apps.accounts.permissions import user_has_custom_perm
from apps.core.models import SystemSetting
from apps.core.utils import calculate_vat_amount, quantize_money
from apps.products.models import Product


class CartCalculationError(ValueError):
    """Raised when cart items or discount parameters are invalid."""


def _parse_non_negative_decimal(raw_val, default=Decimal("0.00")):
    if raw_val is None or str(raw_val).strip() == "":
        return default
    try:
        val = quantize_money(Decimal(str(raw_val).strip()))
    except (InvalidOperation, ValueError) as exc:
        raise CartCalculationError(f"Invalid monetary value: {raw_val}") from exc
    if val < Decimal("0.00"):
        raise CartCalculationError("Monetary values cannot be negative.")
    return val


def evaluate_pos_cart(*, items_payload, order_discount_raw=Decimal("0.00"), user=None):
    """
    Authoritative backend POS cart calculator using Decimal arithmetic.
    `items_payload`: list of dicts `{"product_id": int, "quantity": int, "item_discount": str|Decimal}`.
    Returns normalized line items and totals without mutating the database.
    """
    if not isinstance(items_payload, list):
        raise CartCalculationError("Invalid cart payload format.")

    setting = SystemSetting.get_solo()
    can_discount = user_has_custom_perm(user, "apply_pos_discount")

    raw_order_discount = _parse_non_negative_decimal(order_discount_raw, Decimal("0.00"))
    if raw_order_discount > Decimal("0.00") and not can_discount:
        raise CartCalculationError("You do not have permission to apply discounts.")

    product_ids = []
    for entry in items_payload:
        try:
            pid = int(entry.get("product_id"))
            product_ids.append(pid)
        except (TypeError, ValueError) as exc:
            raise CartCalculationError("Invalid product ID in cart.") from exc

    products_map = {
        p.pk: p
        for p in Product.objects.select_related("category", "brand").filter(
            pk__in=product_ids, is_active=True
        )
    }

    normalized_lines = []
    subtotal_gross = Decimal("0.00")
    item_discounts_total = Decimal("0.00")

    for entry in items_payload:
        pid = int(entry.get("product_id"))
        product = products_map.get(pid)
        if product is None:
            raise CartCalculationError(f"Product ID {pid} is unavailable or inactive.")

        try:
            qty = int(entry.get("quantity", 0))
        except (TypeError, ValueError) as exc:
            raise CartCalculationError(f"Invalid quantity for {product.sku}.") from exc

        if qty <= 0:
            raise CartCalculationError(f"Quantity for {product.sku} must be at least 1.")

        if not setting.allow_negative_stock and qty > product.current_stock:
            raise CartCalculationError(
                f"Insufficient stock for {product.name} ({product.sku}): "
                f"requested {qty}, available {product.current_stock}."
            )

        unit_price = quantize_money(product.effective_price)
        gross_line = quantize_money(unit_price * Decimal(qty))

        raw_item_disc = _parse_non_negative_decimal(entry.get("item_discount"), Decimal("0.00"))
        if raw_item_disc > Decimal("0.00") and not can_discount:
            raise CartCalculationError("You do not have permission to apply item discounts.")
        if raw_item_disc > gross_line:
            raise CartCalculationError(
                f"Discount for {product.name} cannot exceed line subtotal ({gross_line:.2f} AED)."
            )

        net_after_item_disc = quantize_money(gross_line - raw_item_disc)
        subtotal_gross = quantize_money(subtotal_gross + gross_line)
        item_discounts_total = quantize_money(item_discounts_total + raw_item_disc)

        normalized_lines.append(
            {
                "product": product,
                "product_id": product.pk,
                "product_name": product.name,
                "sku": product.sku,
                "quantity": qty,
                "unit_cost": quantize_money(product.cost_price),
                "unit_price": unit_price,
                "gross_line": gross_line,
                "item_discount": raw_item_disc,
                "net_after_item_disc": net_after_item_disc,
                "tax_rate": quantize_money(product.tax_rate),
                "available_stock": product.current_stock,
            }
        )

    net_before_order_discount = quantize_money(subtotal_gross - item_discounts_total)
    if raw_order_discount > net_before_order_discount:
        raise CartCalculationError("Order discount cannot exceed cart subtotal after item discounts.")

    # Allocate order-level discount proportionally across lines so per-item VAT stays exact
    remaining_order_disc = raw_order_discount
    total_tax = Decimal("0.00")
    grand_total = Decimal("0.00")

    for idx, line in enumerate(normalized_lines):
        if raw_order_discount == Decimal("0.00") or net_before_order_discount == Decimal("0.00"):
            allocated_order_disc = Decimal("0.00")
        elif idx == len(normalized_lines) - 1:
            allocated_order_disc = remaining_order_disc
        else:
            share = (line["net_after_item_disc"] * raw_order_discount) / net_before_order_discount
            allocated_order_disc = quantize_money(share)
            remaining_order_disc = quantize_money(remaining_order_disc - allocated_order_disc)

        line_discount_total = quantize_money(line["item_discount"] + allocated_order_disc)
        taxable_amount = quantize_money(line["gross_line"] - line_discount_total)
        tax_amount = calculate_vat_amount(taxable_amount, line["tax_rate"])
        line_total = quantize_money(taxable_amount + tax_amount)

        line["allocated_order_discount"] = allocated_order_disc
        line["total_discount"] = line_discount_total
        line["taxable_amount"] = taxable_amount
        line["tax_amount"] = tax_amount
        line["line_total"] = line_total

        total_tax = quantize_money(total_tax + tax_amount)
        grand_total = quantize_money(grand_total + line_total)

    total_discount = quantize_money(item_discounts_total + raw_order_discount)
    taxable_subtotal = quantize_money(subtotal_gross - total_discount)

    return {
        "lines": normalized_lines,
        "subtotal": subtotal_gross,
        "item_discounts": item_discounts_total,
        "order_discount": raw_order_discount,
        "total_discount": total_discount,
        "taxable_subtotal": taxable_subtotal,
        "tax_total": total_tax,
        "grand_total": grand_total,
    }