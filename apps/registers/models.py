from decimal import Decimal

from django.apps import apps
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import OperationalError, ProgrammingError, models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class RegisterSessionStatus(models.TextChoices):
    OPEN = "open", "Open"
    CLOSED = "closed", "Closed"


class CashRegister(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=32, unique=True, db_index=True)
    location = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Cash Register"
        verbose_name_plural = "Cash Registers"

    def __str__(self):
        return f"{self.name} ({self.code})"


class CashRegisterSession(TimeStampedModel):
    register = models.ForeignKey(
        CashRegister,
        on_delete=models.PROTECT,
        related_name="sessions",
    )
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="register_sessions",
    )

    opening_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    expected_cash_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    closing_balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    variance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=16,
        choices=RegisterSessionStatus.choices,
        default=RegisterSessionStatus.OPEN,
        db_index=True,
    )
    opened_at = models.DateTimeField(default=timezone.now, db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-opened_at", "-id"]
        indexes = [
            models.Index(fields=["status", "opened_at"], name="idx_reg_sess_status_open"),
            models.Index(fields=["cashier", "status"], name="idx_reg_sess_cashier_status"),
        ]
        verbose_name = "Cash Register Session"
        verbose_name_plural = "Cash Register Sessions"

    def __str__(self):
        return f"{self.register.code} · {self.cashier.username} ({self.get_status_display()})"

    def get_cash_expenses_total(self):
        end_time = self.closed_at or timezone.now()
        try:
            ExpenseModel = apps.get_model("expenses", "Expense")
            total = (
                ExpenseModel.objects.filter(
                    payment_method="cash",
                    created_at__gte=self.opened_at,
                    created_at__lte=end_time,
                ).aggregate(total=models.Sum("amount"))["total"]
                or Decimal("0.00")
            )
            return total
        except (LookupError, ProgrammingError, OperationalError):
            return Decimal("0.00")