import json
import uuid

from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.permissions import cashier_required, user_has_custom_perm
from apps.cashier.services import CartCalculationError, evaluate_pos_cart
from apps.core.models import SystemSetting
from apps.customers.models import Customer
from apps.products.models import Category, Product


def _serialize_product_card(product):
    return {
        "id": product.pk,
        "name": product.name,
        "sku": product.sku,
        "barcode": product.barcode or "",
        "category_id": product.category_id,
        "category_name": product.category.name if product.category else "Uncategorized",
        "selling_price": f"{product.selling_price:.2f}",
        "effective_price": f"{product.effective_price:.2f}",
        "has_discount": bool(
            product.discount_price is not None and product.discount_price < product.selling_price
        ),
        "tax_rate": f"{product.tax_rate:.2f}",
        "current_stock": product.current_stock,
        "minimum_stock": product.minimum_stock,
        "image_url": product.image.url if product.image else "",
    }


@cashier_required
def pos_terminal_view(request):
    setting = SystemSetting.get_solo()
    categories = Category.objects.filter(is_active=True).order_by("name")
    products_qs = (
        Product.objects.filter(is_active=True)
        .select_related("category", "brand")
        .order_by("name")[:60]
    )
    initial_products = [_serialize_product_card(p) for p in products_qs]
    customers = Customer.objects.filter(is_active=True).order_by("full_name")[:50]

    can_apply_discount = user_has_custom_perm(request.user, "apply_pos_discount")

    return render(
        request,
        "cashier/pos.html",
        {
            "page_title": "POS Terminal",
            "active_nav": "pos",
            "breadcrumbs": [
                {"label": "Cashier", "url": "/cashier/pos/"},
                {"label": "New Sale", "url": ""},
            ],
            "categories": categories,
            "initial_products": initial_products,
            "customers": customers,
            "can_apply_discount": can_apply_discount,
            "allow_negative_stock": setting.allow_negative_stock,
            "checkout_token": str(uuid.uuid4()),
        },
    )


@require_GET
@cashier_required
def pos_product_search_api(request):
    q = (request.GET.get("q") or "").strip()
    category_id = (request.GET.get("category") or "").strip()

    qs = Product.objects.filter(is_active=True).select_related("category", "brand")
    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(sku__icontains=q)
            | Q(barcode__icontains=q)
        )
    if category_id.isdigit():
        qs = qs.filter(category_id=int(category_id))

    products = [_serialize_product_card(p) for p in qs.order_by("name")[:60]]
    return JsonResponse({"ok": True, "products": products})


@require_GET
@cashier_required
def pos_barcode_lookup_api(request):
    barcode = (request.GET.get("barcode") or "").strip()
    if not barcode:
        return JsonResponse({"ok": False, "error": "Barcode is required."}, status=400)

    product = (
        Product.objects.filter(is_active=True)
        .select_related("category", "brand")
        .filter(Q(barcode__iexact=barcode) | Q(sku__iexact=barcode))
        .first()
    )
    if product is None:
        return JsonResponse(
            {"ok": False, "error": f"No active product found for barcode '{barcode}'."},
            status=404,
        )

    setting = SystemSetting.get_solo()
    if not setting.allow_negative_stock and product.current_stock <= 0:
        return JsonResponse(
            {"ok": False, "error": f"'{product.name}' is currently out of stock."},
            status=400,
        )

    return JsonResponse({"ok": True, "product": _serialize_product_card(product)})


@require_POST
@cashier_required
def pos_cart_preview_api(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON body."}, status=400)

    items = payload.get("items", [])
    order_discount = payload.get("order_discount", "0.00")

    try:
        summary = evaluate_pos_cart(
            items_payload=items,
            order_discount_raw=order_discount,
            user=request.user,
        )
    except CartCalculationError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    serialized_lines = [
        {
            "product_id": line["product_id"],
            "product_name": line["product_name"],
            "sku": line["sku"],
            "quantity": line["quantity"],
            "unit_price": f"{line['unit_price']:.2f}",
            "gross_line": f"{line['gross_line']:.2f}",
            "item_discount": f"{line['item_discount']:.2f}",
            "total_discount": f"{line['total_discount']:.2f}",
            "tax_rate": f"{line['tax_rate']:.2f}",
            "tax_amount": f"{line['tax_amount']:.2f}",
            "line_total": f"{line['line_total']:.2f}",
            "available_stock": line["available_stock"],
        }
        for line in summary["lines"]
    ]

    return JsonResponse(
        {
            "ok": True,
            "lines": serialized_lines,
            "totals": {
                "subtotal": f"{summary['subtotal']:.2f}",
                "total_discount": f"{summary['total_discount']:.2f}",
                "taxable_subtotal": f"{summary['taxable_subtotal']:.2f}",
                "tax_total": f"{summary['tax_total']:.2f}",
                "grand_total": f"{summary['grand_total']:.2f}",
            },
        }
    )