from decimal import Decimal

from django import forms
from django.utils import timezone

from apps.expenses.models import Expense, ExpenseCategory


class ExpenseCategoryForm(forms.ModelForm):
    class Meta:
        model = ExpenseCategory
        fields = ["name", "description", "is_active"]
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. Utilities, Packaging, Rent"}
            ),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Optional description"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = [
            "title",
            "category",
            "amount",
            "expense_date",
            "payment_method",
            "reference",
            "notes",
        ]
        widgets = {
            "title": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. DEWA / Utility bill or Bags"}
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "amount": forms.NumberInput(
                attrs={"class": "form-control tabular-nums", "step": "0.01", "min": "0.01"}
            ),
            "expense_date": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "payment_method": forms.Select(attrs={"class": "form-select"}),
            "reference": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Receipt / voucher #"}
            ),
            "notes": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Additional expense details"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = ExpenseCategory.objects.filter(is_active=True).order_by("name")
        if not self.instance.pk and not self.initial.get("expense_date"):
            self.initial["expense_date"] = timezone.localdate().isoformat()
        if not self.instance.pk and not self.initial.get("amount"):
            self.initial["amount"] = Decimal("0.00")