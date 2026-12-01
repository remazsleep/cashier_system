from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.shortcuts import redirect

from apps.accounts.permissions import is_admin_user
from apps.cashier.views import pos_terminal_view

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
            "phase": 9,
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
    return redirect("cashier:pos_terminal")


def cashier_pos_shell(request):
    return pos_terminal_view(request)

from django.http import JsonResponse
from django.shortcuts import render

from apps.accounts.permissions import admin_required
from apps.reports.services import build_dashboard_overview

@admin_required
def admin_dashboard_view(request):
    overview = build_dashboard_overview()
    return render(
        request,
        "core/admin_dashboard.html",
        {
            "page_title": "Admin Dashboard",
            "active_nav": "dashboard",
            "breadcrumbs": [
                {"label": "Home", "url": "/"},
                {"label": "Admin Dashboard", "url": ""},
            ],
            "overview": overview,
        },
    )