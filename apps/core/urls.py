from django.urls import path

from apps.core import views

app_name = "core"

urlpatterns = [
    path("", views.home_redirect, name="home"),
    path("admin-dashboard/", views.admin_dashboard_shell, name="admin_dashboard_shell"),
    path("cashier/pos/", views.cashier_pos_shell, name="cashier_pos_shell"),
    path("health/", views.health_check, name="health_check"),
]