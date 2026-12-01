from django.urls import path

from apps.inventory import views

app_name = "inventory"

urlpatterns = [
    path("", views.movement_list, name="movement_list"),
    path("movements/", views.movement_list, name="movement_report"),
    path("purchases/", views.purchase_list, name="purchase_list"),
    path("purchases/add/", views.purchase_create, name="purchase_create"),
    path("purchases/<int:pk>/", views.purchase_detail, name="purchase_detail"),
    path("valuation/", views.valuation_report, name="valuation_report"),
]