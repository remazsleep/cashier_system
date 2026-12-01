from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.permissions import admin_required, custom_permission_required
from apps.core.utils import quantize_money
from apps.inventory.forms import PurchaseOrderForm, PurchaseOrderItemFormSet, StockMovementForm
from apps.inventory.models import MovementType, PurchaseOrder, StockMovement
from apps.inventory.services import (
    StockMovementError,
    create_and_receive_purchase_order,
    record_stock_movement,
)
from apps.products.models import Category, Product


@admin_required
@custom_permission_required("manage_inventory")
def movement_list(request):
    movement_form = StockMovementForm()

    if request.method == "POST":
        movement_form = StockMovementForm(request.POST)
        if movement_form.is_valid():
            try:
                mv = record_stock_movement(
                    product=movement_form.cleaned_data["product"],
                    movement_type=movement_form.cleaned_data["movement_type"],
                    quantity_input=movement_form.cleaned_data["quantity"],
                    user=request.user,
                    reference=movement_form.cleaned_data["reference"],
                    notes=movement_form.cleaned_data["notes"],
                )
                messages.success(
                    request,
                    f"Recorded {mv.get_movement_type_display()} ({mv.quantity:+d}) for "
                    f"{mv.product.sku}. Stock: {mv.previous_quantity} -> {mv.new_quantity}.",
                )
                return redirect("inventory:movement_list")
            except StockMovementError as exc:
                messages.error(request, str(exc))
        else:
            messages.error(request, "Please fix the stock movement errors below.")

    qs = StockMovement.objects.select_related("product", "user").all()
    q = (request.GET.get("q") or "").strip()
    mv_type = (request.GET.get("type") or "").strip()

    if q:
        qs = qs.filter(
            Q(product__name__icontains=q)
            | Q(product__sku__icontains=q)
            | Q(reference__icontains=q)
            | Q(notes__icontains=q)
        )
    if mv_type:
        qs = qs.filter(movement_type=mv_type)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    low_stock_products = Product.objects.filter(
        is_active=True, current_stock__lte=F("minimum_stock")
    ).select_related("category")

    return render(
        request,
        "inventory/movement_list.html",
        {
            "page_title": "Inventory & Stock Movements",
            "active_nav": "inventory",
            "breadcrumbs": [
                {"label": "Administration", "url": "/admin-dashboard/"},
                {"label": "Inventory", "url": ""},
            ],
            "movement_form": movement_form,
            "page_obj": page_obj,
            "movement_types": MovementType.choices,
            "low_stock_products": low_stock_products,
            "filters": {"q": q, "type": mv_type},
        },
    )


@admin_required
@custom_permission_required("manage_inventory")
def purchase_list(request):
    qs = PurchaseOrder.objects.prefetch_related("items__product").select_related("created_by").all()
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(reference_number__icontains=q) | Q(supplier_name__icontains=q)
        )

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "inventory/purchase_list.html",
        {
            "page_title": "Purchase Entries",
            "active_nav": "inventory",
            "breadcrumbs": [
                {"label": "Inventory", "url": "/inventory/"},
                {"label": "Purchases", "url": ""},
            ],
            "page_obj": page_obj,
            "q": q,
        },
    )


@admin_required
@custom_permission_required("manage_inventory")
def purchase_create(request):
    po_instance = PurchaseOrder()
    if request.method == "POST":
        form = PurchaseOrderForm(request.POST)
        formset = PurchaseOrderItemFormSet(request.POST, instance=po_instance)
        if form.is_valid() and formset.is_valid():
            items_data = []
            for item_form in formset.forms:
                cd = item_form.cleaned_data
                if not cd or cd.get("DELETE") or not cd.get("product"):
                    continue
                items_data.append(
                    {
                        "product": cd["product"],
                        "quantity": cd["quantity"],
                        "unit_cost": cd["unit_cost"],
                    }
                )
            try:
                po = create_and_receive_purchase_order(
                    reference_number=form.cleaned_data["reference_number"],
                    supplier_name=form.cleaned_data["supplier_name"],
                    purchase_date=form.cleaned_data["purchase_date"],
                    items_data=items_data,
                    user=request.user,
                    notes=form.cleaned_data["notes"],
                )
                messages.success(
                    request,
                    f"Purchase '{po.reference_number}' received and stock movements recorded.",
                )
                return redirect("inventory:purchase_detail", pk=po.pk)
            except StockMovementError as exc:
                messages.error(request, str(exc))
        else:
            messages.error(request, "Please correct the purchase form or line item errors.")
    else:
        form = PurchaseOrderForm()
        formset = PurchaseOrderItemFormSet(instance=po_instance)

    for item_form in formset.forms:
        if "product" in item_form.fields:
            item_form.fields["product"].queryset = Product.objects.filter(is_active=True).order_by("name")

    return render(
        request,
        "inventory/purchase_form.html",
        {
            "page_title": "New Purchase Entry",
            "active_nav": "inventory",
            "form": form,
            "formset": formset,
            "breadcrumbs": [
                {"label": "Purchases", "url": "/inventory/purchases/"},
                {"label": "New Purchase", "url": ""},
            ],
        },
    )


@admin_required
@custom_permission_required("manage_inventory")
def purchase_detail(request, pk):
    po = get_object_or_404(
        PurchaseOrder.objects.prefetch_related("items__product").select_related("created_by"),
        pk=pk,
    )
    return render(
        request,
        "inventory/purchase_detail.html",
        {
            "page_title": f"Purchase {po.reference_number}",
            "active_nav": "inventory",
            "purchase": po,
            "breadcrumbs": [
                {"label": "Purchases", "url": "/inventory/purchases/"},
                {"label": po.reference_number, "url": ""},
            ],
        },
    )


@admin_required
@custom_permission_required("manage_inventory")
def valuation_report(request):
    category_id = (request.GET.get("category") or "").strip()
    only_low = request.GET.get("low_stock") == "1"

    qs = Product.objects.filter(is_active=True).select_related("category", "brand").order_by("name")
    if category_id.isdigit():
        qs = qs.filter(category_id=int(category_id))
    if only_low:
        qs = qs.filter(current_stock__lte=F("minimum_stock"))

    rows = []
    total_cost_value = Decimal("0.00")
    total_retail_value = Decimal("0.00")
    total_units = 0

    for prod in qs:
        qty = max(0, prod.current_stock)
        cost_val = quantize_money(Decimal(qty) * prod.cost_price)
        retail_val = quantize_money(Decimal(qty) * prod.effective_price)
        total_units += qty
        total_cost_value = quantize_money(total_cost_value + cost_val)
        total_retail_value = quantize_money(total_retail_value + retail_val)
        rows.append(
            {
                "product": prod,
                "cost_value": cost_val,
                "retail_value": retail_val,
            }
        )

    return render(
        request,
        "inventory/valuation_report.html",
        {
            "page_title": "Stock Valuation & Low-Stock Report",
            "active_nav": "inventory",
            "breadcrumbs": [
                {"label": "Inventory", "url": "/inventory/"},
                {"label": "Stock Valuation", "url": ""},
            ],
            "rows": rows,
            "categories": Category.objects.filter(is_active=True).order_by("name"),
            "selected_category": category_id,
            "only_low": only_low,
            "total_units": total_units,
            "total_cost_value": total_cost_value,
            "total_retail_value": total_retail_value,
        },
    )