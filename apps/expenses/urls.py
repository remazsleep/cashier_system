from django.urls import path

from apps.expenses import views

app_name = "expenses"

urlpatterns = [
    path("", views.expense_list_view, name="expense_list"),
    path("add/", views.expense_create_view, name="expense_create"),
    path("<int:pk>/edit/", views.expense_edit_view, name="expense_edit"),
    path("<int:pk>/delete/", views.expense_delete_view, name="expense_delete"),
    path("categories/", views.expense_category_list_view, name="category_list"),
    path("report/", views.expense_report_view, name="expense_report"),
]