from django.urls import path

from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("api/admin-dashboard/", views.admin_dashboard_api, name="admin_dashboard_api"),
]