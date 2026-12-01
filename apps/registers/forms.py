from decimal import Decimal

from django import forms

from apps.registers.models import CashRegister


class CashRegisterForm(forms.ModelForm):
    class Meta:
        model = CashRegister
        fields = ["name", "code", "location", "is_active"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. Main Counter Register 1"}
            ),
            "code": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. REG-01"}
            ),
            "location": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. Ground Floor Front"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class OpenShiftForm(forms.Form):
    register = forms.ModelChoiceField(
        queryset=CashRegister.objects.filter(is_active=True).order_by("name"),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    opening_balance = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
        initial=Decimal("0.00"),
        widget=forms.NumberInput(
            attrs={"class": "form-control tabular-nums", "step": "0.01", "min": "0.00"}
        ),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={"class": "form-control", "rows": 2, "placeholder": "Opening drawer notes"}
        ),
    )


class CloseShiftForm(forms.Form):
    closing_balance = forms.DecimalField(
        min_value=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={"class": "form-control tabular-nums", "step": "0.01", "min": "0.00"}
        ),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={"class": "form-control", "rows": 2, "placeholder": "Closing count or variance notes"}
        ),
    )