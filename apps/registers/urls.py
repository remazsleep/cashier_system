from django.urls import path

from apps.registers import views

app_name = "registers"

urlpatterns = [
    path("", views.register_list_view, name="register_list"),
    path("shift/", views.shift_workspace_view, name="shift_workspace"),
    path("sessions/", views.session_list_view, name="session_list"),
    path("sessions/<int:pk>/", views.session_detail_view, name="session_detail"),
]