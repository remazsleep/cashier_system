from django.contrib import admin

from apps.sales.models import Payment, Sale, SaleItem


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    readonly_fields = (
        "product",
        "product_name_snapshot",
        "sku_snapshot",
        "quantity",
        "unit_price",
        "unit_cost",
        "discount_amount",
        "tax_rate",
        "tax_amount",
        "line_total",
    )


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    readonly_fields = ("method", "amount", "reference")


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = (
        "invoice_number",
        "customer",
        "cashier",
        "grand_total",
        "paid_amount",
        "change_amount",
        "status",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("invoice_number", "customer__full_name", "customer__phone", "cashier__username")
    inlines = [SaleItemInline, PaymentInline]