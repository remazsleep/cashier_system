from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TimeStampedModel
from apps.core.utils import quantize_money


class Customer(TimeStampedModel):
    full_name = models.CharField(max_length=160, db_index=True)
    phone = models.CharField(max_length=30, unique=True, db_index=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    total_purchases = models.PositiveIntegerField(default=0)
    total_spending = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["full_name"]
        indexes = [
            models.Index(fields=["full_name", "phone"], name="idx_cust_name_phone"),
            models.Index(fields=["-total_spending"], name="idx_cust_total_spending"),
        ]
        verbose_name = "Customer"
        verbose_name_plural = "Customers"

    def clean(self):
        super().clean()
        if self.full_name:
            self.full_name = self.full_name.strip()
        if self.phone:
            normalized = "".join(ch for ch in self.phone.strip() if ch.isdigit() or ch == "+")
            if not normalized:
                raise ValidationError({"phone": "Enter a valid phone number."})
            self.phone = normalized

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def average_order_value(self):
        if self.total_purchases <= 0:
            return Decimal("0.00")
        return quantize_money(self.total_spending / Decimal(self.total_purchases))

    def __str__(self):
        return f"{self.full_name} ({self.phone})"