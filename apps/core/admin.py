from django.contrib import admin

from apps.core.models import SystemSetting


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = (
        "store_name",
        "currency_code",
        "default_vat_rate",
        "allow_negative_stock",
        "allow_multiple_open_registers",
        "updated_at",
    )
    readonly_fields = ("created_at", "updated_at")