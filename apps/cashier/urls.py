from django.urls import path

from apps.cashier import views

app_name = "cashier"

urlpatterns = [
    path("pos/", views.pos_terminal_view, name="pos_terminal"),
    path("api/products/", views.pos_product_search_api, name="pos_product_search_api"),
    path("api/barcode-lookup/", views.pos_barcode_lookup_api, name="pos_barcode_lookup_api"),
    path("api/cart-preview/", views.pos_cart_preview_api, name="pos_cart_preview_api"),
]