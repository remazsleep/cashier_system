import csv
from io import StringIO

from django.http import StreamingHttpResponse
from django.shortcuts import render

from apps.accounts.permissions import admin_required, custom_permission_required
from apps.reports.services import (
    build_inventory_report,
    build_sales_and_pnl_report,
    build_shifts_report,
    parse_date_range,
)


def _csv_safe(value):
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _stream_csv(filename, header_row, rows_iter):
    def generator():
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow([_csv_safe(col) for col in header_row])
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)

        for row in rows_iter:
            writer.writerow([_csv_safe(col) for col in row])
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    response = StreamingHttpResponse(generator(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@admin_required
@custom_permission_required("view_reports")
def reports_home_view(request):
    date_from, date_to = parse_date_range(
        request.GET.get("date_from", ""),
        request.GET.get("date_to", ""),
        default_days=30,
    )
    summary = build_sales_and_pnl_report(date_from, date_to)
    inv_summary = build_inventory_report()

    return render(
        request,
        "reports/reports_home.html",
        {
            "page_title": "Reports & Analytics",
            "active_nav": "reports",
            "breadcrumbs": [
                {"label": "Administration", "url": "/admin-dashboard/"},
                {"label": "Reports & Analytics", "url": ""},
            ],
            "summary": summary,
            "inv_summary": inv_summary,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
        },
    )


@admin_required
@custom_permission_required("view_reports")
def sales_report_view(request):
    date_from, date_to = parse_date_range(
        request.GET.get("date_from", ""),
        request.GET.get("date_to", ""),
        default_days=30,
    )
    report = build_sales_and_pnl_report(date_from, date_to)

    if request.GET.get("format") == "csv":
        sales_rows = (
            (
                s.invoice_number,
                s.created_at.strftime("%Y-%m-%d %H:%M"),
                s.customer.full_name if s.customer else "Guest Customer",
                s.cashier.username,
                s.subtotal,
                s.discount_amount,
                s.tax_amount,
                s.grand_total,
            )
            for s in report["sales_queryset"]
        )
        return _stream_csv(
            f"sales_report_{date_from}_{date_to}.csv",
            [
                "Invoice",
                "Date",
                "Customer",
                "Cashier",
                "Subtotal",
                "Discount",
                "VAT",
                "Grand Total",
            ],
            sales_rows,
        )

    return render(
        request,
        "reports/sales_report.html",
        {
            "page_title": "Sales Report",
            "active_nav": "reports",
            "breadcrumbs": [
                {"label": "Reports", "url": "/reports/"},
                {"label": "Sales Report", "url": ""},
            ],
            "report": report,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
        },
    )


@admin_required
@custom_permission_required("view_reports")
def profit_loss_report_view(request):
    date_from, date_to = parse_date_range(
        request.GET.get("date_from", ""),
        request.GET.get("date_to", ""),
        default_days=30,
    )
    report = build_sales_and_pnl_report(date_from, date_to)

    if request.GET.get("format") == "csv":
        pnl_rows = [
            ("Gross Sales Revenue", report["revenue"]),
            ("Net Sales Before VAT", report["subtotal"]),
            ("Total Discounts Given", report["discounts"]),
            ("VAT Collected", report["vat_collected"]),
            ("Cost of Goods Sold (COGS)", report["cogs_total"]),
            ("Gross Profit", report["gross_profit"]),
            ("Operating Expenses", report["total_expenses"]),
            ("Net Profit / (Loss)", report["net_profit"]),
        ]
        return _stream_csv(
            f"profit_loss_{date_from}_{date_to}.csv",
            ["Metric", "Amount"],
            pnl_rows,
        )

    return render(
        request,
        "reports/profit_loss_report.html",
        {
            "page_title": "Profit & Loss Report",
            "active_nav": "reports",
            "breadcrumbs": [
                {"label": "Reports", "url": "/reports/"},
                {"label": "Profit & Loss", "url": ""},
            ],
            "report": report,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
        },
    )


@admin_required
@custom_permission_required("view_reports")
def inventory_report_view(request):
    report = build_inventory_report()

    if request.GET.get("format") == "csv":
        inv_rows = (
            (
                r["product"].sku,
                r["product"].name,
                r["product"].category.name if r["product"].category else "",
                r["product"].current_stock,
                r["product"].minimum_stock,
                r["product"].cost_price,
                r["stock_value"],
                r["product"].selling_price,
                r["retail_value"],
            )
            for r in report["rows"]
        )
        return _stream_csv(
            "inventory_valuation.csv",
            [
                "SKU",
                "Product",
                "Category",
                "Current Stock",
                "Min Stock",
                "Unit Cost",
                "Stock Value",
                "Selling Price",
                "Retail Value",
            ],
            inv_rows,
        )

    return render(
        request,
        "reports/inventory_report.html",
        {
            "page_title": "Inventory Valuation Report",
            "active_nav": "reports",
            "breadcrumbs": [
                {"label": "Reports", "url": "/reports/"},
                {"label": "Inventory Valuation", "url": ""},
            ],
            "report": report,
        },
    )


@admin_required
@custom_permission_required("view_reports")
def shifts_report_view(request):
    date_from, date_to = parse_date_range(
        request.GET.get("date_from", ""),
        request.GET.get("date_to", ""),
        default_days=30,
    )
    report = build_shifts_report(date_from, date_to)

    if request.GET.get("format") == "csv":
        shift_rows = (
            (
                s.pk,
                s.register.code,
                s.cashier.username,
                s.status,
                s.opened_at.strftime("%Y-%m-%d %H:%M"),
                s.closed_at.strftime("%Y-%m-%d %H:%M") if s.closed_at else "",
                s.opening_balance,
                s.expected_cash_balance,
                s.closing_balance if s.closing_balance is not None else "",
                s.variance if s.variance is not None else "",
            )
            for s in report["sessions"]
        )
        return _stream_csv(
            f"shifts_report_{date_from}_{date_to}.csv",
            [
                "Session ID",
                "Register",
                "Cashier",
                "Status",
                "Opened At",
                "Closed At",
                "Opening Balance",
                "Expected Cash",
                "Closing Balance",
                "Variance",
            ],
            shift_rows,
        )

    return render(
        request,
        "reports/shifts_report.html",
        {
            "page_title": "Shift Reconciliation Report",
            "active_nav": "reports",
            "breadcrumbs": [
                {"label": "Reports", "url": "/reports/"},
                {"label": "Shift Reconciliation", "url": ""},
            ],
            "report": report,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
        },
    )