from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.permissions import admin_required, cashier_required, is_admin_user
from apps.registers.forms import CashRegisterForm, CloseShiftForm, OpenShiftForm
from apps.registers.models import CashRegister, CashRegisterSession, RegisterSessionStatus
from apps.registers.services import (
    RegisterSessionError,
    close_register_session,
    compute_session_metrics,
    get_active_session_for_cashier,
    open_register_session,
)


@cashier_required
def shift_workspace_view(request):
    active_session = get_active_session_for_cashier(request.user)
    open_form = OpenShiftForm()
    close_form = CloseShiftForm()

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "open_shift":
            open_form = OpenShiftForm(request.POST)
            if open_form.is_valid():
                try:
                    sess = open_register_session(
                        register=open_form.cleaned_data["register"],
                        cashier=request.user,
                        opening_balance_raw=open_form.cleaned_data["opening_balance"],
                        notes=open_form.cleaned_data["notes"],
                    )
                    messages.success(
                        request,
                        f"Shift opened on {sess.register.name} with opening balance {sess.opening_balance}.",
                    )
                    return redirect("registers:shift_workspace")
                except RegisterSessionError as exc:
                    messages.error(request, str(exc))
            else:
                messages.error(request, "Please fix the opening shift form errors.")

        elif action == "close_shift":
            if active_session is None:
                messages.error(request, "You do not have an open shift to close.")
                return redirect("registers:shift_workspace")
            close_form = CloseShiftForm(request.POST)
            if close_form.is_valid():
                try:
                    closed = close_register_session(
                        session=active_session,
                        closing_balance_raw=close_form.cleaned_data["closing_balance"],
                        notes=close_form.cleaned_data["notes"],
                    )
                    messages.success(
                        request,
                        f"Shift closed. Expected: {closed.expected_cash_balance}, "
                        f"Closing: {closed.closing_balance}, Variance: {closed.variance}.",
                    )
                    return redirect("registers:session_detail", pk=closed.pk)
                except RegisterSessionError as exc:
                    messages.error(request, str(exc))
            else:
                messages.error(request, "Please enter a valid closing cash amount.")

    metrics = compute_session_metrics(active_session) if active_session else None
    recent_sessions = (
        CashRegisterSession.objects.select_related("register", "cashier")
        .filter(cashier=request.user)
        .order_by("-opened_at")[:10]
    )

    return render(
        request,
        "registers/shift_workspace.html",
        {
            "page_title": "Cash Register Shift",
            "active_nav": "register",
            "breadcrumbs": [
                {"label": "Home", "url": "/"},
                {"label": "Cash Register Shift", "url": ""},
            ],
            "active_session": active_session,
            "metrics": metrics,
            "open_form": open_form,
            "close_form": close_form,
            "recent_sessions": recent_sessions,
        },
    )


@admin_required
def register_list_view(request):
    form = CashRegisterForm()
    if request.method == "POST":
        form = CashRegisterForm(request.POST)
        if form.is_valid():
            reg = form.save()
            messages.success(request, f"Cash register '{reg.name}' created.")
            return redirect("registers:register_list")
        messages.error(request, "Please fix the cash register form errors.")

    registers = CashRegister.objects.all().order_by("name")
    open_sessions_by_reg = {
        s.register_id: s
        for s in CashRegisterSession.objects.select_related("cashier").filter(
            status=RegisterSessionStatus.OPEN
        )
    }

    rows = [
        {
            "register": r,
            "active_session": open_sessions_by_reg.get(r.pk),
        }
        for r in registers
    ]

    return render(
        request,
        "registers/register_list.html",
        {
            "page_title": "Cash Registers",
            "active_nav": "registers",
            "breadcrumbs": [
                {"label": "Administration", "url": "/admin-dashboard/"},
                {"label": "Cash Registers", "url": ""},
            ],
            "rows": rows,
            "form": form,
        },
    )


@cashier_required
def session_list_view(request):
    qs = CashRegisterSession.objects.select_related("register", "cashier").all()
    if not is_admin_user(request.user):
        qs = qs.filter(cashier=request.user)

    status_filter = (request.GET.get("status") or "").strip()
    if status_filter in {RegisterSessionStatus.OPEN, RegisterSessionStatus.CLOSED}:
        qs = qs.filter(status=status_filter)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "registers/session_list.html",
        {
            "page_title": "Shift Sessions & Reconciliation",
            "active_nav": "registers" if is_admin_user(request.user) else "shift_summary",
            "breadcrumbs": [
                {"label": "Cash Register Shift", "url": "/registers/shift/"},
                {"label": "Shift Sessions", "url": ""},
            ],
            "page_obj": page_obj,
            "status_filter": status_filter,
        },
    )


@cashier_required
def session_detail_view(request, pk):
    session = get_object_or_404(
        CashRegisterSession.objects.select_related("register", "cashier"),
        pk=pk,
    )
    if not is_admin_user(request.user) and session.cashier_id != request.user.pk:
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied("You can only view your own shift sessions.")

    metrics = compute_session_metrics(session)
    return render(
        request,
        "registers/session_detail.html",
        {
            "page_title": f"Shift #{session.pk} - {session.register.code}",
            "active_nav": "registers" if is_admin_user(request.user) else "shift_summary",
            "session": session,
            "metrics": metrics,
            "breadcrumbs": [
                {"label": "Shift Sessions", "url": "/registers/sessions/"},
                {"label": f"Shift #{session.pk}", "url": ""},
            ],
        },
    )