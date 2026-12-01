from django.urls import path

from apps.customers import views

app_name = "customers"

urlpatterns = [
    path("", views.customer_list, name="customer_list"),
    path("add/", views.customer_create, name="customer_create"),
    path("report/", views.customer_sales_report, name="customer_sales_report"),
    path("api/search/", views.customer_search_api, name="customer_search_api"),
    path("api/quick-create/", views.customer_quick_create_api, name="customer_quick_create_api"),
    path("<int:pk>/", views.customer_detail, name="customer_detail"),
    path("<int:pk>/edit/", views.customer_edit, name="customer_edit"),
    path("<int:pk>/deactivate/", views.customer_deactivate, name="customer_deactivate"),
]