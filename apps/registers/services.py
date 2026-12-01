from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.utils import quantize_money
from apps.registers.models import CashRegister, CashRegisterSession, RegisterSessionStatus
from apps.sales.models import Payment, PaymentMethod, SaleStatus


class RegisterSessionError(ValueError):
    """Raised when a cash register shift operation is invalid."""


def _parse_non_negative_money(raw_value, label="Amount"):
    try:
        amount = quantize_money(Decimal(str(raw_value).strip()))
    except (InvalidOperation, AttributeError, ValueError) as exc:
        raise RegisterSessionError(f"Invalid {label.lower()}: {raw_value}") from exc
    if amount < Decimal("0.00"):
        raise RegisterSessionError(f"{label} cannot be negative.")
    return amount


def get_active_session_for_cashier(user):
    if not user or not getattr(user, "is_authenticated", False):
        return None
    return (
        CashRegisterSession.objects.select_related("register", "cashier")
        .filter(cashier=user, status=RegisterSessionStatus.OPEN)
        .order_by("-opened_at")
        .first()
    )


def compute_session_metrics(session):
    """
    Calculates cash sales, non-cash sales, total sales, cash expenses,
    and expected cash drawer balance for `session`.
    """
    end_time = session.closed_at or timezone.now()

    cash_sales_total = (
        Payment.objects.filter(
            method=PaymentMethod.CASH,
            sale__status=SaleStatus.COMPLETED,
            sale__cashier=session.cashier,
            sale__created_at__gte=session.opened_at,
            sale__created_at__lte=end_time,
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    non_cash_sales_total = (
        Payment.objects.filter(
            sale__status=SaleStatus.COMPLETED,
            sale__cashier=session.cashier,
            sale__created_at__gte=session.opened_at,
            sale__created_at__lte=end_time,
        )
        .exclude(method=PaymentMethod.CASH)
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    cash_expenses = quantize_money(session.get_cash_expenses_total())
    cash_sales_q = quantize_money(cash_sales_total)
    non_cash_q = quantize_money(non_cash_sales_total)
    expected_cash = quantize_money(session.opening_balance + cash_sales_q - cash_expenses)

    return {
        "opening_balance": quantize_money(session.opening_balance),
        "cash_sales": cash_sales_q,
        "non_cash_sales": non_cash_q,
        "total_sales": quantize_money(cash_sales_q + non_cash_q),
        "cash_expenses": cash_expenses,
        "expected_cash_balance": expected_cash,
    }


def open_register_session(*, register, cashier, opening_balance_raw, notes=""):
    if not cashier or not getattr(cashier, "is_authenticated", False):
        raise RegisterSessionError("Authenticated cashier is required.")

    opening_balance = _parse_non_negative_money(opening_balance_raw, "Opening balance")

    with transaction.atomic():
        locked_register = CashRegister.objects.select_for_update().filter(
            pk=register.pk, is_active=True
        ).first()
        if locked_register is None:
            raise RegisterSessionError("Selected cash register is inactive or unavailable.")

        if CashRegisterSession.objects.select_for_update().filter(
            cashier=cashier, status=RegisterSessionStatus.OPEN
        ).exists():
            raise RegisterSessionError("You already have an open cash register shift.")

        if CashRegisterSession.objects.select_for_update().filter(
            register=locked_register, status=RegisterSessionStatus.OPEN
        ).exists():
            raise RegisterSessionError(
                f"Register '{locked_register.name}' is currently in use by another open shift."
            )

        session = CashRegisterSession.objects.create(
            register=locked_register,
            cashier=cashier,
            opening_balance=opening_balance,
            expected_cash_balance=opening_balance,
            status=RegisterSessionStatus.OPEN,
            opened_at=timezone.now(),
            notes=(notes or "").strip(),
        )
        return session


def close_register_session(*, session, closing_balance_raw, notes=""):
    closing_balance = _parse_non_negative_money(closing_balance_raw, "Closing balance")

    with transaction.atomic():
        locked_session = (
            CashRegisterSession.objects.select_for_update()
            .select_related("register", "cashier")
            .filter(pk=session.pk)
            .first()
        )
        if locked_session is None:
            raise RegisterSessionError("Shift session not found.")
        if locked_session.status != RegisterSessionStatus.OPEN:
            raise RegisterSessionError("This shift session is already closed.")

        now = timezone.now()
        locked_session.closed_at = now
        metrics = compute_session_metrics(locked_session)
        expected_cash = metrics["expected_cash_balance"]
        variance = quantize_money(closing_balance - expected_cash)

        locked_session.expected_cash_balance = expected_cash
        locked_session.closing_balance = closing_balance
        locked_session.variance = variance
        locked_session.status = RegisterSessionStatus.CLOSED
        if notes:
            extra = notes.strip()
            locked_session.notes = (
                f"{locked_session.notes}\n{extra}".strip() if locked_session.notes else extra
            )

        locked_session.save(
            update_fields=[
                "closed_at",
                "expected_cash_balance",
                "closing_balance",
                "variance",
                "status",
                "notes",
                "updated_at",
            ]
        )
        return locked_session