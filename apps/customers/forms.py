from django import forms
from django.core.exceptions import ValidationError

from apps.customers.models import Customer


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["full_name", "phone", "email", "address", "notes", "is_active"]
        widgets = {
            "full_name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Full name"}
            ),
            "phone": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. +971501234567"}
            ),
            "email": forms.EmailInput(
                attrs={"class": "form-control", "placeholder": "Optional email address"}
            ),
            "address": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Street, area, emirate"}
            ),
            "notes": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Customer preferences or notes"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_phone(self):
        raw = self.cleaned_data.get("phone") or ""
        normalized = "".join(ch for ch in raw.strip() if ch.isdigit() or ch == "+")
        if not normalized:
            raise ValidationError("Enter a valid phone number.")
        qs = Customer.objects.filter(phone=normalized)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A customer with this phone number already exists.")
        return normalized