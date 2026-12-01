from django.contrib import admin

from apps.inventory.models import PurchaseOrder, PurchaseOrderItem, StockMovement


class PurchaseOrderItemInline(admin.TabularInline):
    model = PurchaseOrderItem
    extra = 0


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ("reference_number", "supplier_name", "purchase_date", "status", "created_by")
    list_filter = ("status", "purchase_date")
    search_fields = ("reference_number", "supplier_name")
    inlines = [PurchaseOrderItemInline]


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "product",
        "movement_type",
        "quantity",
        "previous_quantity",
        "new_quantity",
        "reference",
        "user",
    )
    list_filter = ("movement_type", "created_at")
    search_fields = ("product__name", "product__sku", "reference")
    readonly_fields = (
        "product",
        "quantity",
        "movement_type",
        "previous_quantity",
        "new_quantity",
        "reference",
        "user",
        "notes",
        "created_at",
    )