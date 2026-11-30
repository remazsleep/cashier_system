from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import OperationalError, ProgrammingError
from django.db.models import Count, DecimalField, F, Sum, Value
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from django.utils import timezone

from apps.accounts.models import RoleChoices, UserProfile
from apps.core.utils import quantize_money

User = get_user_model()
ZERO_DECIMAL = Value(Decimal("0.00"), output_field=DecimalField(max_digits=14, decimal_places=2))


def _get_model_if_ready(app_label, model_name):
    try:
        return apps.get_model(app_label, model_name)
    except LookupError:
        return None


def resolve_date_range(preset="this_month", start_str="", end_str=""):
    today = timezone.localdate()
    preset = (preset or "this_month").strip().lower()

    if preset == "today":
        start_date, end_date = today, today
        label = "Today"
    elif preset == "yesterday":
        yesterday = today - timedelta(days=1)
        start_date, end_date = yesterday, yesterday
        label = "Yesterday"
    elif preset == "last_7_days":
        start_date = today - timedelta(days=6)
        end_date = today
        label = "Last 7 Days"
    elif preset == "last_30_days":
        start_date = today - timedelta(days=29)
        end_date = today
        label = "Last 30 Days"
    elif preset == "last_month":
        first_of_this_month = today.replace(day=1)
        end_date = first_of_this_month - timedelta(days=1)
        start_date = end_date.replace(day=1)
        label = "Last Month"
    elif preset == "custom" and start_str and end_str:
        try:
            parsed_start = date.fromisoformat(start_str)
            parsed_end = date.fromisoformat(end_str)
            if parsed_start <= parsed_end:
                start_date, end_date = parsed_start, parsed_end
            else:
                start_date, end_date = parsed_end, parsed_start
            label = f"{start_date.isoformat()} to {end_date.isoformat()}"
        except ValueError:
            start_date = today.replace(day=1)
            end_date = today
            preset = "this_month"
            label = "This Month"
    else:
        preset = "this_month"
        start_date = today.replace(day=1)
        end_date = today
        label = "This Month"

    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(start_date, time.min), tz)
    end_dt = timezone.make_aware(datetime.combine(end_date, time.max), tz)

    return {
        "preset": preset,
        "label": label,
        "start_date": start_date,
        "end_date": end_date,
        "start_dt": start_dt,
        "end_dt": end_dt,
    }


def _safe_completed_sales_qs(SaleModel, start_dt=None, end_dt=None):
    qs = SaleModel.objects.filter(status="completed")
    if start_dt is not None:
        qs = qs.filter(created_at__gte=start_dt)
    if end_dt is not None:
        qs = qs.filter(created_at__lte=end_dt)
    return qs


def get_admin_dashboard_metrics(preset="this_month", start_str="", end_str=""):
    date_range = resolve_date_range(preset=preset, start_str=start_str, end_str=end_str)
    today = timezone.localdate()
    tz = timezone.get_current_timezone()
    today_start = timezone.make_aware(datetime.combine(today, time.min), tz)
    today_end = timezone.make_aware(datetime.combine(today, time.max), tz)
    month_start = timezone.make_aware(datetime.combine(today.replace(day=1), time.min), tz)

    SaleModel = _get_model_if_ready("sales", "Sale")
    SaleItemModel = _get_model_if_ready("sales", "SaleItem")
    PaymentModel = _get_model_if_ready("sales", "Payment")
    ProductModel = _get_model_if_ready("products", "Product")
    ExpenseModel = _get_model_if_ready("expenses", "Expense")

    total_sales_today = Decimal("0.00")
    total_sales_this_month = Decimal("0.00")
    orders_today = 0
    total_revenue = Decimal("0.00")
    gross_profit = Decimal("0.00")
    total_products = 0
    low_stock_products = 0

    active_cashiers = UserProfile.objects.filter(
        role=RoleChoices.CASHIER,
        user__is_active=True,
    ).count()

    daily_sales_labels = []
    daily_sales_values = []

    monthly_sales_labels = []
    monthly_sales_values = []

    category_labels = []
    category_values = []

    best_products_labels = []
    best_products_values = []

    cashier_labels = []
    cashier_values = []

    rev_vs_exp_labels = []
    rev_series = []
    exp_series = []

    payment_labels = []
    payment_values = []

    # 1. Product counts (real ORM query when Product table exists)
    if ProductModel is not None:
        try:
            active_products = ProductModel.objects.filter(is_active=True)
            total_products = active_products.count()
            low_stock_products = active_products.filter(
                current_stock__lte=F("minimum_stock")
            ).count()
        except (ProgrammingError, OperationalError):
            total_products = 0
            low_stock_products = 0

    # 2. Sales, Revenue, Gross Profit & Sales Charts
    if SaleModel is not None:
        try:
            today_agg = _safe_completed_sales_qs(SaleModel, today_start, today_end).aggregate(
                total=Coalesce(Sum("grand_total"), ZERO_DECIMAL),
                orders=Count("id"),
            )
            total_sales_today = quantize_money(today_agg["total"])
            orders_today = int(today_agg["orders"] or 0)

            month_agg = _safe_completed_sales_qs(SaleModel, month_start, today_end).aggregate(
                total=Coalesce(Sum("grand_total"), ZERO_DECIMAL),
            )
            total_sales_this_month = quantize_money(month_agg["total"])

            period_sales_qs = _safe_completed_sales_qs(
                SaleModel, date_range["start_dt"], date_range["end_dt"]
            )
            period_agg = period_sales_qs.aggregate(
                revenue=Coalesce(Sum("grand_total"), ZERO_DECIMAL),
            )
            total_revenue = quantize_money(period_agg["revenue"])

            # Daily Sales Chart across selected date range
            daily_rows = (
                period_sales_qs.annotate(day=TruncDate("created_at", tzinfo=tz))
                .values("day")
                .annotate(total=Coalesce(Sum("grand_total"), ZERO_DECIMAL))
                .order_by("day")
            )
            daily_map = {row["day"]: quantize_money(row["total"]) for row in daily_rows if row["day"]}
            cursor_day = date_range["start_date"]
            while cursor_day <= date_range["end_date"]:
                daily_sales_labels.append(cursor_day.strftime("%d %b"))
                daily_sales_values.append(float(daily_map.get(cursor_day, Decimal("0.00"))))
                cursor_day += timedelta(days=1)

            # Monthly Sales Chart (Trailing 12 months)
            twelve_months_ago = (today.replace(day=1) - timedelta(days=335)).replace(day=1)
            twelve_months_dt = timezone.make_aware(
                datetime.combine(twelve_months_ago, time.min), tz
            )
            monthly_rows = (
                _safe_completed_sales_qs(SaleModel, twelve_months_dt, today_end)
                .annotate(month=TruncMonth("created_at", tzinfo=tz))
                .values("month")
                .annotate(total=Coalesce(Sum("grand_total"), ZERO_DECIMAL))
                .order_by("month")
            )
            monthly_map = {
                (row["month"].year, row["month"].month): quantize_money(row["total"])
                for row in monthly_rows
                if row["month"]
            }

            # Expense map for Revenue vs Expenses
            expense_monthly_map = {}
            if ExpenseModel is not None:
                try:
                    exp_rows = (
                        ExpenseModel.objects.filter(expense_date__gte=twelve_months_ago)
                        .annotate(month=TruncMonth("expense_date"))
                        .values("month")
                        .annotate(total=Coalesce(Sum("amount"), ZERO_DECIMAL))
                        .order_by("month")
                    )
                    expense_monthly_map = {
                        (row["month"].year, row["month"].month): quantize_money(row["total"])
                        for row in exp_rows
                        if row["month"]
                    }
                except (ProgrammingError, OperationalError):
                    expense_monthly_map = {}

            y_cursor, m_cursor = twelve_months_ago.year, twelve_months_ago.month
            for _ in range(12):
                month_label = date(y_cursor, m_cursor, 1).strftime("%b %Y")
                rev_val = monthly_map.get((y_cursor, m_cursor), Decimal("0.00"))
                exp_val = expense_monthly_map.get((y_cursor, m_cursor), Decimal("0.00"))

                monthly_sales_labels.append(month_label)
                monthly_sales_values.append(float(rev_val))

                rev_vs_exp_labels.append(month_label)
                rev_series.append(float(rev_val))
                exp_series.append(float(exp_val))

                if m_cursor == 12:
                    y_cursor += 1
                    m_cursor = 1
                else:
                    m_cursor += 1

            # Sales by Cashier
            cashier_rows = (
                period_sales_qs.values(
                    "cashier__username",
                    "cashier__first_name",
                    "cashier__last_name",
                )
                .annotate(total=Coalesce(Sum("grand_total"), ZERO_DECIMAL))
                .order_by("-total")[:10]
            )
            for row in cashier_rows:
                full_name = f"{row['cashier__first_name'] or ''} {row['cashier__last_name'] or ''}".strip()
                cashier_labels.append(full_name or row["cashier__username"] or "Unknown")
                cashier_values.append(float(quantize_money(row["total"])))

        except (ProgrammingError, OperationalError):
            pass

    # 3. Gross Profit, Sales by Category & Best-Selling Products from SaleItem snapshots
    if SaleItemModel is not None:
        try:
            period_items = SaleItemModel.objects.filter(
                sale__status="completed",
                sale__created_at__gte=date_range["start_dt"],
                sale__created_at__lte=date_range["end_dt"],
            )
            profit_agg = period_items.aggregate(
                net_sales=Coalesce(Sum(F("total") - F("tax_amount")), ZERO_DECIMAL),
                total_cost=Coalesce(Sum(F("unit_cost") * F("quantity")), ZERO_DECIMAL),
            )
            gross_profit = quantize_money(
                profit_agg["net_sales"] - profit_agg["total_cost"]
            )

            cat_rows = (
                period_items.values("product__category__name")
                .annotate(total=Coalesce(Sum("total"), ZERO_DECIMAL))
                .order_by("-total")[:8]
            )
            for row in cat_rows:
                category_labels.append(row["product__category__name"] or "Uncategorized")
                category_values.append(float(quantize_money(row["total"])))

            top_prod_rows = (
                period_items.values("product_name")
                .annotate(total=Coalesce(Sum("total"), ZERO_DECIMAL))
                .order_by("-total")[:8]
            )
            for row in top_prod_rows:
                best_products_labels.append(row["product_name"] or "Item")
                best_products_values.append(float(quantize_money(row["total"])))
        except (ProgrammingError, OperationalError):
            gross_profit = Decimal("0.00")

    # 4. Payment Methods Breakdown
    if PaymentModel is not None:
        try:
            pay_rows = (
                PaymentModel.objects.filter(
                    sale__status="completed",
                    sale__created_at__gte=date_range["start_dt"],
                    sale__created_at__lte=date_range["end_dt"],
                )
                .values("method")
                .annotate(total=Coalesce(Sum("amount"), ZERO_DECIMAL))
                .order_by("-total")
            )
            method_display = {
                "cash": "Cash",
                "card": "Credit / Debit Card",
                "bank_transfer": "Bank Transfer",
                "other": "Other",
            }
            for row in pay_rows:
                raw_method = row["method"] or "other"
                payment_labels.append(method_display.get(raw_method, raw_method.title()))
                payment_values.append(float(quantize_money(row["total"])))
        except (ProgrammingError, OperationalError):
            pass

    # Ensure daily labels populate cleanly even before Sales table exists
    if not daily_sales_labels:
        cursor_day = date_range["start_date"]
        while cursor_day <= date_range["end_date"]:
            daily_sales_labels.append(cursor_day.strftime("%d %b"))
            daily_sales_values.append(0.0)
            cursor_day += timedelta(days=1)

    if not monthly_sales_labels:
        twelve_months_ago = (today.replace(day=1) - timedelta(days=335)).replace(day=1)
        y_cursor, m_cursor = twelve_months_ago.year, twelve_months_ago.month
        for _ in range(12):
            month_label = date(y_cursor, m_cursor, 1).strftime("%b %Y")
            monthly_sales_labels.append(month_label)
            monthly_sales_values.append(0.0)
            rev_vs_exp_labels.append(month_label)
            rev_series.append(0.0)
            exp_series.append(0.0)
            if m_cursor == 12:
                y_cursor += 1
                m_cursor = 1
            else:
                m_cursor += 1

    return {
        "filters": {
            "preset": date_range["preset"],
            "label": date_range["label"],
            "start_date": date_range["start_date"].isoformat(),
            "end_date": date_range["end_date"].isoformat(),
        },
        "kpis": {
            "total_sales_today": f"{total_sales_today:,.2f}",
            "total_sales_this_month": f"{total_sales_this_month:,.2f}",
            "orders_today": orders_today,
            "total_revenue": f"{total_revenue:,.2f}",
            "gross_profit": f"{gross_profit:,.2f}",
            "total_products": total_products,
            "low_stock_products": low_stock_products,
            "active_cashiers": active_cashiers,
        },
        "charts": {
            "daily_sales": {
                "labels": daily_sales_labels,
                "values": daily_sales_values,
            },
            "monthly_sales": {
                "labels": monthly_sales_labels,
                "values": monthly_sales_values,
            },
            "sales_by_category": {
                "labels": category_labels,
                "values": category_values,
            },
            "best_selling_products": {
                "labels": best_products_labels,
                "values": best_products_values,
            },
            "sales_by_cashier": {
                "labels": cashier_labels,
                "values": cashier_values,
            },
            "revenue_vs_expenses": {
                "labels": rev_vs_exp_labels,
                "revenue": rev_series,
                "expenses": exp_series,
            },
            "payment_methods": {
                "labels": payment_labels,
                "values": payment_values,
            },
        },
    }