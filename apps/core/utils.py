from decimal import Decimal, ROUND_HALF_UP


TWO_PLACES = Decimal("0.01")
HUNDRED = Decimal("100")


def quantize_money(value):
    if value is None:
        return Decimal("0.00")
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def calculate_vat_amount(net_amount, vat_rate):
    net = quantize_money(net_amount)
    rate = Decimal(str(vat_rate or "0.00"))
    return quantize_money((net * rate) / HUNDRED)