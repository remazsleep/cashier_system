from django.urls import path

from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("", views.reports_home_view, name="reports_home"),
    path("sales/", views.sales_report_view, name="sales_report"),
    path("profit-loss/", views.profit_loss_report_view, name="profit_loss_report"),
    path("inventory/", views.inventory_report_view, name="inventory_report"),
    path("shifts/", views.shifts_report_view, name="shifts_report"),
]