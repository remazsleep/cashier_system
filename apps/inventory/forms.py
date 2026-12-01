from decimal import Decimal

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from apps.inventory.models import MovementType, PurchaseOrder, PurchaseOrderItem
from apps.products.models import Product


class StockMovementForm(forms.Form):
    ALLOWED_MANUAL_TYPES = [
        (MovementType.STOCK_IN, "Stock In (+)"),
        (MovementType.STOCK_OUT, "Stock Out (-)"),
        (MovementType.ADJUSTMENT, "Stock Adjustment (+/- signed)"),
    ]

    product = forms.ModelChoiceField(
        queryset=Product.objects.filter(is_active=True).order_by("name"),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    movement_type = forms.ChoiceField(
        choices=ALLOWED_MANUAL_TYPES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    quantity = forms.IntegerField(
        widget=forms.NumberInput(
            attrs={
                "class": "form-control tabular-nums",
                "placeholder": "e.g. 25 or -3 for adjustment",
            }
        ),
        help_text="Use positive numbers for Stock In / Stock Out; signed (+/-) for Stock Adjustment.",
    )
    reference = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g. ADJ-2026-001 or Batch #"}
        ),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={"class": "form-control", "rows": 2, "placeholder": "Reason or notes"}
        ),
    )

    def clean_quantity(self):
        qty = self.cleaned_data["quantity"]
        if qty == 0:
            raise forms.ValidationError("Quantity cannot be zero.")
        return qty


class PurchaseOrderForm(forms.ModelForm):
    class Meta:
        model = PurchaseOrder
        fields = ["reference_number", "supplier_name", "purchase_date", "notes"]
        widgets = {
            "reference_number": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. PO-2026-001"}
            ),
            "supplier_name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Supplier company name"}
            ),
            "purchase_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "notes": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Delivery or invoice notes"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk and not self.initial.get("purchase_date"):
            self.initial["purchase_date"] = timezone.localdate().isoformat()


class BasePurchaseItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        valid_items = 0
        for form in self.forms:
            if not hasattr(form, "cleaned_data"):
                continue
            if form.cleaned_data.get("DELETE"):
                continue
            product = form.cleaned_data.get("product")
            quantity = form.cleaned_data.get("quantity")
            unit_cost = form.cleaned_data.get("unit_cost")
            if product or quantity or unit_cost is not None:
                if not product:
                    form.add_error("product", "Select a product.")
                if not quantity or quantity <= 0:
                    form.add_error("quantity", "Quantity must be at least 1.")
                if unit_cost is None or unit_cost < Decimal("0.00"):
                    form.add_error("unit_cost", "Unit cost cannot be negative.")
                if product and quantity and quantity > 0 and unit_cost is not None and unit_cost >= Decimal("0.00"):
                    valid_items += 1

        if valid_items == 0:
            raise forms.ValidationError("Add at least one valid product line item.")


PurchaseOrderItemFormSet = inlineformset_factory(
    PurchaseOrder,
    PurchaseOrderItem,
    formset=BasePurchaseItemFormSet,
    fields=["product", "quantity", "unit_cost"],
    extra=3,
    can_delete=True,
    widgets={
        "product": forms.Select(attrs={"class": "form-select form-select-sm"}),
        "quantity": forms.NumberInput(
            attrs={"class": "form-control form-control-sm tabular-nums", "min": "1"}
        ),
        "unit_cost": forms.NumberInput(
            attrs={"class": "form-control form-control-sm tabular-nums", "step": "0.01", "min": "0.00"}
        ),
    },
)