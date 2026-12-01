from django.contrib import admin

from apps.registers.models import CashRegister, CashRegisterSession


@admin.register(CashRegister)
class CashRegisterAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "location", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "code", "location")


@admin.register(CashRegisterSession)
class CashRegisterSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "register",
        "cashier",
        "status",
        "opening_balance",
        "expected_cash_balance",
        "closing_balance",
        "variance",
        "opened_at",
        "closed_at",
    )
    list_filter = ("status", "register", "opened_at")
    search_fields = ("cashier__username", "register__name", "register__code")