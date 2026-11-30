from django.http import JsonResponse
from django.shortcuts import render

from apps.accounts.permissions import admin_required
from apps.reports.services import get_admin_dashboard_metrics


def _build_kpi_cards(kpis, currency_code, range_label):
    return [
        {
            "key": "total_sales_today",
            "label": "Total Sales Today",
            "value": f"{currency_code} {kpis['total_sales_today']}",
            "subtext": "Completed sales today (Asia/Dubai)",
            "icon": "bi-cash-stack",
            "tone": "primary",
        },
        {
            "key": "total_sales_this_month",
            "label": "Total Sales This Month",
            "value": f"{currency_code} {kpis['total_sales_this_month']}",
            "subtext": "Month-to-date gross sales",
            "icon": "bi-calendar2-check",
            "tone": "success",
        },
        {
            "key": "orders_today",
            "label": "Orders Today",
            "value": str(kpis["orders_today"]),
            "subtext": "Completed POS receipts today",
            "icon": "bi-bag-check",
            "tone": "info",
        },
        {
            "key": "total_revenue",
            "label": "Total Revenue",
            "value": f"{currency_code} {kpis['total_revenue']}",
            "subtext": f"Period: {range_label}",
            "icon": "bi-graph-up-arrow",
            "tone": "primary",
        },
        {
            "key": "gross_profit",
            "label": "Gross Profit",
            "value": f"{currency_code} {kpis['gross_profit']}",
            "subtext": f"Net sales minus cost ({range_label})",
            "icon": "bi-coin",
            "tone": "success",
        },
        {
            "key": "total_products",
            "label": "Total Products",
            "value": str(kpis["total_products"]),
            "subtext": "Active catalog items",
            "icon": "bi-box-seam",
            "tone": "secondary",
        },
        {
            "key": "low_stock_products",
            "label": "Low Stock Products",
            "value": str(kpis["low_stock_products"]),
            "subtext": "At or below minimum stock",
            "icon": "bi-exclamation-triangle",
            "tone": "warning",
        },
        {
            "key": "active_cashiers",
            "label": "Active Cashiers",
            "value": str(kpis["active_cashiers"]),
            "subtext": "Enabled cashier accounts",
            "icon": "bi-person-badge",
            "tone": "info",
        },
    ]


@admin_required
def admin_dashboard_view(request):
    preset = request.GET.get("preset", "this_month")
    start_date = request.GET.get("start_date", "")
    end_date = request.GET.get("end_date", "")

    metrics = get_admin_dashboard_metrics(
        preset=preset,
        start_str=start_date,
        end_str=end_date,
    )
    kpi_cards = _build_kpi_cards(
        metrics["kpis"],
        currency_code="AED",
        range_label=metrics["filters"]["label"],
    )

    date_presets = [
        ("today", "Today"),
        ("yesterday", "Yesterday"),
        ("last_7_days", "Last 7 Days"),
        ("last_30_days", "Last 30 Days"),
        ("this_month", "This Month"),
        ("last_month", "Last Month"),
        ("custom", "Custom Range"),
    ]

    return render(
        request,
        "admin/dashboard.html",
        {
            "page_title": "Admin Analytics Dashboard",
            "active_nav": "dashboard",
            "breadcrumbs": [
                {"label": "Administration", "url": "/admin-dashboard/"},
                {"label": "Dashboard", "url": ""},
            ],
            "metrics": metrics,
            "kpi_cards": kpi_cards,
            "date_presets": date_presets,
        },
    )


@admin_required
def admin_dashboard_api(request):
    preset = request.GET.get("preset", "this_month")
    start_date = request.GET.get("start_date", "")
    end_date = request.GET.get("end_date", "")

    metrics = get_admin_dashboard_metrics(
        preset=preset,
        start_str=start_date,
        end_str=end_date,
    )
    return JsonResponse(metrics)