from django.urls import path

from apps.core import views

app_name = "core"

urlpatterns = [
    path("", views.ui_preview, name="ui_preview"),
    path("health/", views.health_check, name="health_check"),
]