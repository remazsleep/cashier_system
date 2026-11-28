from decimal import Decimal
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SystemSetting(TimeStampedModel):
    store_name = models.CharField(
        max_length=150,
        default=settings.POS_STORE_NAME,
    )
    tax_registration_number = models.CharField(
        max_length=50,
        blank=True,
        default=settings.POS_STORE_TRN,
    )
    store_address = models.TextField(blank=True)
    store_phone = models.CharField(max_length=30, blank=True)
    currency_code = models.CharField(
        max_length=10,
        default=settings.POS_CURRENCY_CODE,
    )
    currency_symbol = models.CharField(
        max_length=10,
        default=settings.POS_CURRENCY_SYMBOL,
    )
    default_vat_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=settings.POS_DEFAULT_VAT_RATE,
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
    )
    allow_negative_stock = models.BooleanField(default=False)
    allow_multiple_open_registers = models.BooleanField(default=False)
    invoice_prefix = models.CharField(max_length=20, default="INV")

    class Meta:
        verbose_name = "System Setting"
        verbose_name_plural = "System Settings"

    def __str__(self):
        return f"{self.store_name} ({self.currency_code})"

    @classmethod
    def get_solo(cls):
        setting = cls.objects.order_by("pk").first()
        if setting is None:
            setting = cls.objects.create()
        return setting