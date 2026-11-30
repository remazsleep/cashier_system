from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError

from apps.core.models import SystemSetting
from apps.products.models import Brand, Category, Product


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Beverages"}),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Optional category notes"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class BrandForm(forms.ModelForm):
    class Meta:
        model = Brand
        fields = ["name", "description", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Al Ain"}),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Optional brand notes"}
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "sku",
            "barcode",
            "category",
            "brand",
            "description",
            "cost_price",
            "selling_price",
            "discount_price",
            "tax_rate",
            "current_stock",
            "minimum_stock",
            "image",
            "is_active",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Product title"}),
            "sku": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. SKU-1001"}),
            "barcode": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Optional EAN/UPC barcode"}
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "brand": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Product description"}
            ),
            "cost_price": forms.NumberInput(
                attrs={"class": "form-control tabular-nums", "step": "0.01", "min": "0.00"}
            ),
            "selling_price": forms.NumberInput(
                attrs={"class": "form-control tabular-nums", "step": "0.01", "min": "0.00"}
            ),
            "discount_price": forms.NumberInput(
                attrs={"class": "form-control tabular-nums", "step": "0.01", "min": "0.00"}
            ),
            "tax_rate": forms.NumberInput(
                attrs={"class": "form-control tabular-nums", "step": "0.01", "min": "0.00", "max": "100.00"}
            ),
            "current_stock": forms.NumberInput(
                attrs={"class": "form-control tabular-nums", "step": "1", "min": "0"}
            ),
            "minimum_stock": forms.NumberInput(
                attrs={"class": "form-control tabular-nums", "step": "1", "min": "0"}
            ),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True).order_by("name")
        self.fields["brand"].queryset = Brand.objects.filter(is_active=True).order_by("name")
        if not self.instance.pk:
            setting = SystemSetting.get_solo()
            self.fields["tax_rate"].initial = setting.default_vat_rate

    def clean_sku(self):
        sku = (self.cleaned_data.get("sku") or "").strip().upper()
        if not sku:
            raise ValidationError("SKU is required.")
        qs = Product.objects.filter(sku__iexact=sku)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A product with this SKU already exists.")
        return sku

    def clean_barcode(self):
        raw = self.cleaned_data.get("barcode")
        barcode = (raw or "").strip()
        if not barcode:
            return None
        qs = Product.objects.filter(barcode=barcode)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A product with this barcode already exists.")
        return barcode

    def clean(self):
        cleaned = super().clean()
        selling_price = cleaned.get("selling_price") or Decimal("0.00")
        discount_price = cleaned.get("discount_price")
        if discount_price is not None and discount_price > selling_price:
            self.add_error(
                "discount_price",
                "Discount price cannot be greater than selling price.",
            )
        return cleaned


class ProductImportForm(forms.Form):
    file = forms.FileField(
        label="Excel (.xlsx) or CSV (.csv) File",
        widget=forms.ClearableFileInput(
            attrs={"class": "form-control", "accept": ".xlsx,.csv"}
        ),
    )

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        name = (uploaded.name or "").lower()
        if not (name.endswith(".xlsx") or name.endswith(".csv")):
            raise ValidationError("Only .xlsx or .csv files are supported.")
        if uploaded.size > 10 * 1024 * 1024:
            raise ValidationError("File size must not exceed 10 MB.")
        return uploaded