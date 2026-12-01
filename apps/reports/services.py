from datetime import datetime, timedelta
from decimal import Decimal

from django.db.models import F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.core.utils import quantize_money
from apps.customers.models import Customer
from apps.expenses.models import Expense
from apps.products.models import Product
from apps.registers.models import CashRegisterSession
from apps.sales.models import Payment, PaymentMethod, Sale, SaleItem, SaleStatus


def parse_date_range(date_from_str="", date_to_str="", default_days=30):
    today = timezone.localdate()
    date_to = today
    date_from = today - timedelta(days=max(1, default_days) - 1)

    if date_from_str:
        try:
            date_from = datetime.strptime(date_from_str.strip(), "%Y-%m-%d").date()
        except ValueError:
            pass

    if date_to_str:
        try:
            date_to = datetime.strptime(date_to_str.strip(), "%Y-%m-%d").date()
        except ValueError:
            pass

    if date_from > date_to:
        date_from, date_to = date_to, date_from

    return date_from, date_to


def _sales_in_range(date_from, date_to):
    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(date_from, datetime.min.time()), tz)
    end_dt = timezone.make_aware(datetime.combine(date_to, datetime.max.time()), tz)
    return Sale.objects.filter(
        status=SaleStatus.COMPLETED,
        created_at__gte=start_dt,
        created_at__lte=end_dt,
    )


def build_sales_and_pnl_report(date_from, date_to):
    sales_qs = _sales_in_range(date_from, date_to).select_related("customer", "cashier")

    sale_agg = sales_qs.aggregate(
        revenue=Sum("grand_total"),
        subtotal=Sum("subtotal"),
        discounts=Sum("discount_amount"),
        vat_collected=Sum("tax_amount"),
    )
    revenue = quantize_money(sale_agg["revenue"] or Decimal("0.00"))
    subtotal = quantize_money(sale_agg["subtotal"] or Decimal("0.00"))
    discounts = quantize_money(sale_agg["discounts"] or Decimal("0.00"))
    vat_collected = quantize_money(sale_agg["vat_collected"] or Decimal("0.00"))
    sales_count = sales_qs.count()

    items_qs = SaleItem.objects.filter(sale__in=sales_qs)
    cogs_total = Decimal("0.00")
    gross_profit_total = Decimal("0.00")
    for row in items_qs.values("quantity", "unit_cost", "line_total"):
        qty = Decimal(row["quantity"] or 0)
        unit_cost = row["unit_cost"] or Decimal("0.00")
        line_total = row["line_total"] or Decimal("0.00")
        line_cost = quantize_money(qty * unit_cost)
        cogs_total = quantize_money(cogs_total + line_cost)
        gross_profit_total = quantize_money(gross_profit_total + (line_total - line_cost))

    expenses_qs = Expense.objects.filter(
        expense_date__gte=date_from,
        expense_date__lte=date_to,
    )
    total_expenses = quantize_money(
        expenses_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    )
    net_profit = quantize_money(gross_profit_total - total_expenses)

    payment_rows = (
        Payment.objects.filter(sale__in=sales_qs)
        .values("method")
        .annotate(total=Sum("amount"))
        .order_by("-total")
    )
    method_labels = dict(PaymentMethod.choices)
    payments_by_method = [
        {
            "method": r["method"],
            "label": method_labels.get(r["method"], r["method"]),
            "total": quantize_money(r["total"] or Decimal("0.00")),
        }
        for r in payment_rows
    ]

    daily_rows = (
        sales_qs.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(day_total=Sum("grand_total"))
        .order_by("day")
    )
    daily_map = {
        r["day"].isoformat(): float(quantize_money(r["day_total"] or Decimal("0.00")))
        for r in daily_rows
        if r["day"] is not None
    }

    chart_labels = []
    chart_values = []
    cur = date_from
    while cur <= date_to:
        iso = cur.isoformat()
        chart_labels.append(iso)
        chart_values.append(daily_map.get(iso, 0.0))
        cur += timedelta(days=1)

    top_products = list(
        items_qs.values("product_name_snapshot", "sku_snapshot")
        .annotate(
            qty_sold=Sum("quantity"),
            line_revenue=Sum("line_total"),
        )
        .order_by("-line_revenue")[:10]
    )
    for prod in top_products:
        prod["line_revenue"] = quantize_money(prod["line_revenue"] or Decimal("0.00"))

    return {
        "date_from": date_from,
        "date_to": date_to,
        "sales_count": sales_count,
        "revenue": revenue,
        "subtotal": subtotal,
        "discounts": discounts,
        "vat_collected": vat_collected,
        "cogs_total": cogs_total,
        "gross_profit": gross_profit_total,
        "total_expenses": total_expenses,
        "net_profit": net_profit,
        "payments_by_method": payments_by_method,
        "top_products": top_products,
        "sales_queryset": sales_qs,
        "chart_labels": chart_labels,
        "chart_values": chart_values,
    }


def build_inventory_report():
    products = list(
        Product.objects.select_related("category", "brand")
        .filter(is_active=True)
        .order_by("name")
    )
    total_stock_value = Decimal("0.00")
    total_retail_value = Decimal("0.00")
    low_stock_products = []

    enriched = []
    for p in products:
        stock_val = quantize_money(Decimal(p.current_stock) * (p.cost_price or Decimal("0.00")))
        retail_val = quantize_money(Decimal(p.current_stock) * (p.selling_price or Decimal("0.00")))
        total_stock_value = quantize_money(total_stock_value + stock_val)
        total_retail_value = quantize_money(total_retail_value + retail_val)
        is_low = p.current_stock <= p.minimum_stock
        if is_low:
            low_stock_products.append(p)
        enriched.append(
            {
                "product": p,
                "stock_value": stock_val,
                "retail_value": retail_val,
                "is_low": is_low,
            }
        )

    return {
        "rows": enriched,
        "total_products": len(products),
        "low_stock_count": len(low_stock_products),
        "total_stock_value": total_stock_value,
        "total_retail_value": total_retail_value,
    }


def build_shifts_report(date_from, date_to):
    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(date_from, datetime.min.time()), tz)
    end_dt = timezone.make_aware(datetime.combine(date_to, datetime.max.time()), tz)

    sessions = list(
        CashRegisterSession.objects.select_related("register", "cashier")
        .filter(opened_at__gte=start_dt, opened_at__lte=end_dt)
        .order_by("-opened_at")
    )
    total_variance = Decimal("0.00")
    for s in sessions:
        if s.variance is not None:
            total_variance = quantize_money(total_variance + s.variance)

    return {
        "date_from": date_from,
        "date_to": date_to,
        "sessions": sessions,
        "total_variance": total_variance,
    }


def build_dashboard_overview():
    today = timezone.localdate()
    report_7d = build_sales_and_pnl_report(today - timedelta(days=6), today)
    report_today = build_sales_and_pnl_report(today, today)

    active_products_count = Product.objects.filter(is_active=True).count()
    low_stock_count = Product.objects.filter(
        is_active=True, current_stock__lte=F("minimum_stock")
    ).count()
    customers_count = Customer.objects.filter(is_active=True).count()
    recent_sales = list(
        Sale.objects.select_related("customer", "cashier")
        .filter(status=SaleStatus.COMPLETED)
        .order_by("-created_at")[:8]
    )

    return {
        "today_revenue": report_today["revenue"],
        "today_sales_count": report_today["sales_count"],
        "today_expenses": report_today["total_expenses"],
        "today_net_profit": report_today["net_profit"],
        "active_products_count": active_products_count,
        "low_stock_count": low_stock_count,
        "customers_count": customers_count,
        "recent_sales": recent_sales,
        "chart_labels": report_7d["chart_labels"],
        "chart_values": report_7d["chart_values"],
    }