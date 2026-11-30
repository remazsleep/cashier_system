from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import redirect, render

from apps.accounts.permissions import cashier_required, is_admin_user
from apps.reports.views import admin_dashboard_view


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
            "phase": 5,
            "database": "postgresql",
            "db_connected": db_connected,
            "timezone": settings.TIME_ZONE,
            "currency": settings.POS_CURRENCY_CODE,
        },
        status=status_code,
    )


@login_required
def home_redirect(request):
    if is_admin_user(request.user):
        return redirect("core:admin_dashboard")
    return redirect("core:cashier_pos_shell")


def admin_dashboard_shell(request):
    return admin_dashboard_view(request)


@cashier_required
def cashier_pos_shell(request):
    return render(
        request,
        "core/ui_preview.html",
        {
            "page_title": "Cashier POS Terminal Shell",
            "active_nav": "pos",
            "breadcrumbs": [
                {"label": "Cashier", "url": "/cashier/pos/"},
                {"label": "POS Terminal Shell", "url": ""},
            ],
            "stat_cards": [
                {
                    "label": "Register Session",
                    "value": "Not Open",
                    "subtext": "Shift management in Phase 11",
                    "icon": "bi-safe2",
                    "tone": "warning",
                },
                {
                    "label": "My Sales Today",
                    "value": "AED 0.00",
                    "subtext": "POS checkout in Phases 9–10",
                    "icon": "bi-receipt",
                    "tone": "primary",
                },
                {
                    "label": "Discount Permission",
                    "value": "Enabled"
                    if request.user.has_perm("accounts.apply_pos_discount")
                    or is_admin_user(request.user)
                    else "Restricted",
                    "subtext": "Controlled by RBAC",
                    "icon": "bi-percent",
                    "tone": "info",
                },
                {
                    "label": "Currency",
                    "value": "AED",
                    "subtext": "5% VAT default",
                    "icon": "bi-currency-exchange",
                    "tone": "success",
                },
            ],
            "sample_columns": [
                {"key": "module", "label": "Cashier Workflow"},
                {"key": "phase", "label": "Phase"},
                {"key": "status", "label": "Status"},
            ],
            "sample_rows": [
                {
                    "module": "Cashier Access & Navigation",
                    "phase": "Phase 4",
                    "status": '<span class="badge text-bg-success-subtle text-success">Active</span>',
                },
                {
                    "module": "POS Cart & Checkout Engine",
                    "phase": "Phase 9–10",
                    "status": '<span class="badge text-bg-light border">Scheduled</span>',
                },
            ],
        },
    )