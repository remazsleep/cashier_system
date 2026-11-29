from django.conf import settings
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import render


def health_check(request):
    db_connected = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            row = cursor.fetchone()
            db_connected = bool(row and row[0] == 1)
    except DatabaseError:
        db_connected = False

    status_code = 200 if db_connected else 503
    return JsonResponse(
        {
            "status": "ok" if db_connected else "degraded",
            "phase": 3,
            "database": "postgresql",
            "db_connected": db_connected,
            "timezone": settings.TIME_ZONE,
            "currency": settings.POS_CURRENCY_CODE,
        },
        status=status_code,
    )


def ui_preview(request):
    stat_cards = [
        {
            "label": "Total Sales Today",
            "value": "AED 0.00",
            "subtext": "Awaiting live sales data",
            "icon": "bi-cash-stack",
            "tone": "primary",
        },
        {
            "label": "Total Sales This Month",
            "value": "AED 0.00",
            "subtext": "Asia/Dubai billing cycle",
            "icon": "bi-graph-up-arrow",
            "tone": "success",
        },
        {
            "label": "Low Stock Products",
            "value": "0",
            "subtext": "Catalog initializes in Phase 6",
            "icon": "bi-exclamation-triangle",
            "tone": "warning",
        },
        {
            "label": "Active Cashiers",
            "value": "0",
            "subtext": "Roles configure in Phase 4",
            "icon": "bi-person-badge",
            "tone": "info",
        },
    ]

    sample_columns = [
        {"key": "module", "label": "Module"},
        {"key": "phase", "label": "Target Phase"},
        {"key": "status", "label": "UI Shell Status"},
    ]
    sample_rows = [
        {
            "module": "Authentication, Roles & Permissions",
            "phase": "Phase 4",
            "status": '<span class="badge text-bg-light border">Ready for Wiring</span>',
        },
        {
            "module": "Admin Analytics & Charts",
            "phase": "Phase 5",
            "status": '<span class="badge text-bg-light border">Ready for Wiring</span>',
        },
        {
            "module": "Cashier POS Terminal",
            "phase": "Phase 9",
            "status": '<span class="badge text-bg-light border">Ready for Wiring</span>',
        },
    ]

    breadcrumbs = [
        {"label": "Home", "url": "/"},
        {"label": "UI Foundation Preview", "url": ""},
    ]

    context = {
        "page_title": "POS System UI Foundation",
        "active_nav": "dashboard",
        "breadcrumbs": breadcrumbs,
        "stat_cards": stat_cards,
        "sample_columns": sample_columns,
        "sample_rows": sample_rows,
    }
    return render(request, "core/ui_preview.html", context)