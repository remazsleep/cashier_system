from decimal import Decimal
import json

from django.apps import apps
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import OperationalError, ProgrammingError
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required, cashier_required, is_admin_user
from apps.core.utils import quantize_money
from apps.customers.forms import CustomerForm
from apps.customers.models import Customer


@cashier_required
def customer_list(request):
    qs = Customer.objects.filter(is_active=True)
    q = (request.GET.get("q") or "").strip()
    sort_by = (request.GET.get("sort") or "name").strip()

    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q))

    sort_map = {
        "name": "full_name",
        "-name": "-full_name",
        "-spending": "-total_spending",
        "-purchases": "-total_purchases",
        "newest": "-created_at",
    }
    qs = qs.order_by(sort_map.get(sort_by, "full_name"))

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "customers/customer_list.html",
        {
            "page_title": "Customers",
            "active_nav": "customers",
            "breadcrumbs": [
                {"label": "Home", "url": "/"},
                {"label": "Customers", "url": ""},
            ],
            "page_obj": page_obj,
            "q": q,
            "sort": sort_by,
            "can_deactivate": is_admin_user(request.user),
        },
    )


@cashier_required
def customer_create(request):
    if request.method == "POST":
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save()
            messages.success(request, f"Customer '{customer.full_name}' registered.")
            return redirect("customers:customer_detail", pk=customer.pk)
        messages.error(request, "Please fix the customer form errors below.")
    else:
        form = CustomerForm(initial={"is_active": True})

    return render(
        request,
        "customers/customer_form.html",
        {
            "page_title": "Register Customer",
            "active_nav": "customers",
            "form": form,
            "is_edit": False,
            "breadcrumbs": [
                {"label": "Customers", "url": "/customers/"},
                {"label": "Register", "url": ""},
            ],
        },
    )


@cashier_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    if request.method == "POST":
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Customer '{updated.full_name}' updated.")
            return redirect("customers:customer_detail", pk=updated.pk)
        messages.error(request, "Please fix the customer form errors below.")
    else:
        form = CustomerForm(instance=customer)

    return render(
        request,
        "customers/customer_form.html",
        {
            "page_title": f"Edit {customer.full_name}",
            "active_nav": "customers",
            "form": form,
            "customer": customer,
            "is_edit": True,
            "breadcrumbs": [
                {"label": "Customers", "url": "/customers/"},
                {"label": customer.full_name, "url": f"/customers/{customer.pk}/"},
                {"label": "Edit", "url": ""},
            ],
        },
    )


@cashier_required
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    sales_history = []
    try:
        SaleModel = apps.get_model("sales", "Sale")
        sales_history = list(
            SaleModel.objects.filter(customer=customer)
            .select_related("cashier")
            .order_by("-created_at")[:50]
        )
    except (LookupError, ProgrammingError, OperationalError):
        sales_history = []

    return render(
        request,
        "customers/customer_detail.html",
        {
            "page_title": f"Customer: {customer.full_name}",
            "active_nav": "customers",
            "customer": customer,
            "sales_history": sales_history,
            "breadcrumbs": [
                {"label": "Customers", "url": "/customers/"},
                {"label": customer.full_name, "url": ""},
            ],
        },
    )


@require_POST
@admin_required
def customer_deactivate(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    customer.is_active = False
    customer.save(update_fields=["is_active", "updated_at"])
    messages.warning(request, f"Customer '{customer.full_name}' has been deactivated.")
    return redirect("customers:customer_list")


@admin_required
def customer_sales_report(request):
    qs = Customer.objects.filter(is_active=True).order_by("-total_spending", "-total_purchases")
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(phone__icontains=q))

    totals = qs.aggregate(
        spending_sum=Sum("total_spending"),
        orders_sum=Sum("total_purchases"),
    )
    total_ltv = quantize_money(totals["spending_sum"] or Decimal("0.00"))
    total_orders = int(totals["orders_sum"] or 0)

    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "customers/customer_report.html",
        {
            "page_title": "Customer Sales & Lifetime Value Report",
            "active_nav": "customers",
            "breadcrumbs": [
                {"label": "Customers", "url": "/customers/"},
                {"label": "Sales Report", "url": ""},
            ],
            "page_obj": page_obj,
            "q": q,
            "total_ltv": total_ltv,
            "total_orders": total_orders,
        },
    )


@cashier_required
def customer_search_api(request):
    q = (request.GET.get("q") or "").strip()
    qs = Customer.objects.filter(is_active=True)
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(phone__icontains=q))
    results = [
        {
            "id": c.pk,
            "full_name": c.full_name,
            "phone": c.phone,
            "email": c.email,
            "total_purchases": c.total_purchases,
            "total_spending": f"{c.total_spending:.2f}",
        }
        for c in qs.order_by("full_name")[:20]
    ]
    return JsonResponse({"customers": results})


@require_POST
@cashier_required
def customer_quick_create_api(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = request.POST

    full_name = (payload.get("full_name") or "").strip()
    phone = (payload.get("phone") or "").strip()
    email = (payload.get("email") or "").strip()
    address = (payload.get("address") or "").strip()

    if not full_name or not phone:
        return JsonResponse(
            {"ok": False, "error": "Full name and phone number are required."},
            status=400,
        )

    customer = Customer(
        full_name=full_name,
        phone=phone,
        email=email,
        address=address,
    )
    try:
        customer.save()
    except ValidationError as exc:
        return JsonResponse({"ok": False, "error": "; ".join(exc.messages)}, status=400)

    return JsonResponse(
        {
            "ok": True,
            "customer": {
                "id": customer.pk,
                "full_name": customer.full_name,
                "phone": customer.phone,
                "email": customer.email,
            },
        },
        status=201,
    )