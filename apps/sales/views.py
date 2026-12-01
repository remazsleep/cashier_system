import json
import uuid

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import cashier_required, is_admin_user
from apps.sales.models import Sale
from apps.sales.services import CheckoutError, process_pos_checkout


@require_POST
@cashier_required
def pos_checkout_api(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON payload."}, status=400)

    try:
        sale, created = process_pos_checkout(
            items_payload=payload.get("items", []),
            payments_payload=payload.get("payments", []),
            order_discount_raw=payload.get("order_discount", "0.00"),
            customer_id=payload.get("customer_id"),
            cashier=request.user,
            checkout_token=payload.get("checkout_token"),
            notes=payload.get("notes", ""),
        )
    except CheckoutError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    return JsonResponse(
        {
            "ok": True,
            "created": created,
            "sale": {
                "id": sale.pk,
                "invoice_number": sale.invoice_number,
                "grand_total": f"{sale.grand_total:.2f}",
                "paid_amount": f"{sale.paid_amount:.2f}",
                "change_amount": f"{sale.change_amount:.2f}",
                "receipt_url": f"/sales/{sale.pk}/receipt/",
                "detail_url": f"/sales/{sale.pk}/",
            },
            "next_checkout_token": str(uuid.uuid4()),
        },
        status=201 if created else 200,
    )


@cashier_required
def sale_list(request):
    qs = Sale.objects.select_related("customer", "cashier").prefetch_related("payments").all()
    if not is_admin_user(request.user):
        qs = qs.filter(cashier=request.user)

    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(invoice_number__icontains=q)
            | Q(customer__full_name__icontains=q)
            | Q(customer__phone__icontains=q)
        )

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "sales/sale_list.html",
        {
            "page_title": "Sales & Invoices",
            "active_nav": "sales" if is_admin_user(request.user) else "sales_history",
            "breadcrumbs": [
                {"label": "Home", "url": "/"},
                {"label": "Sales", "url": ""},
            ],
            "page_obj": page_obj,
            "q": q,
        },
    )


@cashier_required
def sale_detail(request, pk):
    sale = get_object_or_404(
        Sale.objects.select_related("customer", "cashier").prefetch_related("items", "payments"),
        pk=pk,
    )
    return render(
        request,
        "sales/sale_detail.html",
        {
            "page_title": f"Invoice {sale.invoice_number}",
            "active_nav": "sales" if is_admin_user(request.user) else "sales_history",
            "sale": sale,
            "breadcrumbs": [
                {"label": "Sales", "url": "/sales/"},
                {"label": sale.invoice_number, "url": ""},
            ],
        },
    )


@cashier_required
def sale_receipt(request, pk):
    sale = get_object_or_404(
        Sale.objects.select_related("customer", "cashier").prefetch_related("items", "payments"),
        pk=pk,
    )
    return render(
        request,
        "sales/sale_receipt.html",
        {
            "page_title": f"Receipt {sale.invoice_number}",
            "sale": sale,
        },
    )