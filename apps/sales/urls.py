from django.urls import path

from apps.sales import views

app_name = "sales"

urlpatterns = [
    path("", views.sale_list, name="sale_list"),
    path("api/checkout/", views.pos_checkout_api, name="pos_checkout_api"),
    path("<int:pk>/", views.sale_detail, name="sale_detail"),
    path("<int:pk>/receipt/", views.sale_receipt, name="sale_receipt"),
]