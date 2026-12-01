from datetime import datetime
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required, custom_permission_required
from apps.core.utils import quantize_money
from apps.expenses.forms import ExpenseCategoryForm, ExpenseForm
from apps.expenses.models import Expense, ExpenseCategory, ExpensePaymentMethod


def _parse_date_param(raw_str):
    if not raw_str:
        return None
    try:
        return datetime.strptime(raw_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _filtered_expenses_queryset(request):
    qs = Expense.objects.select_related("category", "recorded_by").all()

    q = (request.GET.get("q") or "").strip()
    category_id = (request.GET.get("category") or "").strip()
    payment_method = (request.GET.get("payment_method") or "").strip()
    date_from_str = (request.GET.get("date_from") or "").strip()
    date_to_str = (request.GET.get("date_to") or "").strip()

    date_from = _parse_date_param(date_from_str)
    date_to = _parse_date_param(date_to_str)

    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(reference__icontains=q)
            | Q(notes__icontains=q)
        )
    if category_id.isdigit():
        qs = qs.filter(category_id=int(category_id))
    if payment_method in {c[0] for c in ExpensePaymentMethod.choices}:
        qs = qs.filter(payment_method=payment_method)
    if date_from:
        qs = qs.filter(expense_date__gte=date_from)
    if date_to:
        qs = qs.filter(expense_date__lte=date_to)

    filters = {
        "q": q,
        "category": category_id,
        "payment_method": payment_method,
        "date_from": date_from.isoformat() if date_from else "",
        "date_to": date_to.isoformat() if date_to else "",
    }
    return qs, filters


@admin_required
@custom_permission_required("manage_expenses")
def expense_list_view(request):
    qs, filters = _filtered_expenses_queryset(request)

    agg = qs.aggregate(total_amt=Sum("amount"), total_cnt=Count("id"))
    total_amount = quantize_money(agg["total_amt"] or Decimal("0.00"))
    total_count = int(agg["total_cnt"] or 0)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "expenses/expense_list.html",
        {
            "page_title": "Expenses",
            "active_nav": "expenses",
            "breadcrumbs": [
                {"label": "Administration", "url": "/admin-dashboard/"},
                {"label": "Expenses", "url": ""},
            ],
            "page_obj": page_obj,
            "categories": ExpenseCategory.objects.filter(is_active=True).order_by("name"),
            "payment_methods": ExpensePaymentMethod.choices,
            "filters": filters,
            "total_amount": total_amount,
            "total_count": total_count,
        },
    )


@admin_required
@custom_permission_required("manage_expenses")
def expense_create_view(request):
    if request.method == "POST":
        form = ExpenseForm(request.POST)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.recorded_by = request.user
            expense.save()
            messages.success(request, f"Expense '{expense.title}' recorded.")
            return redirect("expenses:expense_list")
        messages.error(request, "Please fix the expense form errors below.")
    else:
        form = ExpenseForm()

    return render(
        request,
        "expenses/expense_form.html",
        {
            "page_title": "Add Expense",
            "active_nav": "expenses",
            "form": form,
            "is_edit": False,
            "breadcrumbs": [
                {"label": "Expenses", "url": "/expenses/"},
                {"label": "Add Expense", "url": ""},
            ],
        },
    )


@admin_required
@custom_permission_required("manage_expenses")
def expense_edit_view(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    if request.method == "POST":
        form = ExpenseForm(request.POST, instance=expense)
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Expense '{updated.title}' updated.")
            return redirect("expenses:expense_list")
        messages.error(request, "Please fix the expense form errors below.")
    else:
        form = ExpenseForm(instance=expense)

    return render(
        request,
        "expenses/expense_form.html",
        {
            "page_title": f"Edit Expense: {expense.title}",
            "active_nav": "expenses",
            "form": form,
            "expense": expense,
            "is_edit": True,
            "breadcrumbs": [
                {"label": "Expenses", "url": "/expenses/"},
                {"label": expense.title, "url": ""},
            ],
        },
    )


@require_POST
@admin_required
@custom_permission_required("manage_expenses")
def expense_delete_view(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    title = expense.title
    expense.delete()
    messages.warning(request, f"Expense '{title}' deleted.")
    return redirect("expenses:expense_list")


@admin_required
@custom_permission_required("manage_expenses")
def expense_category_list_view(request):
    form = ExpenseCategoryForm()
    if request.method == "POST":
        form = ExpenseCategoryForm(request.POST)
        if form.is_valid():
            cat = form.save()
            messages.success(request, f"Expense category '{cat.name}' saved.")
            return redirect("expenses:category_list")
        messages.error(request, "Please fix the category form errors.")

    categories = ExpenseCategory.objects.annotate(
        expense_count=Count("expenses"),
        expense_sum=Sum("expenses__amount"),
    ).order_by("name")

    return render(
        request,
        "expenses/category_list.html",
        {
            "page_title": "Expense Categories",
            "active_nav": "expenses",
            "breadcrumbs": [
                {"label": "Expenses", "url": "/expenses/"},
                {"label": "Categories", "url": ""},
            ],
            "categories": categories,
            "form": form,
        },
    )


@admin_required
@custom_permission_required("manage_expenses")
def expense_report_view(request):
    qs, filters = _filtered_expenses_queryset(request)

    by_category_qs = (
        qs.values("category__name")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("-total")
    )
    by_category = [
        {
            "category_name": row["category__name"] or "Uncategorized",
            "total": quantize_money(row["total"] or Decimal("0.00")),
            "count": int(row["count"] or 0),
        }
        for row in by_category_qs
    ]

    grand_total = quantize_money(
        qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    )

    return render(
        request,
        "expenses/expense_report.html",
        {
            "page_title": "Expense Summary Report",
            "active_nav": "expenses",
            "breadcrumbs": [
                {"label": "Expenses", "url": "/expenses/"},
                {"label": "Expense Report", "url": ""},
            ],
            "by_category": by_category,
            "grand_total": grand_total,
            "filters": filters,
        },
    )