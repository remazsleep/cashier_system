import csv
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO

from django.db import transaction
from django.http import HttpResponse
from openpyxl import Workbook, load_workbook

from apps.core.utils import quantize_money
from apps.products.models import Brand, Category, Product

EXPORT_HEADERS = [
    "SKU",
    "Barcode",
    "Name",
    "Category",
    "Brand",
    "Cost Price (AED)",
    "Selling Price (AED)",
    "Discount Price (AED)",
    "VAT Rate (%)",
    "Current Stock",
    "Minimum Stock",
    "Active",
    "Description",
]


def export_products_csv(queryset):
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(EXPORT_HEADERS)

    for p in queryset:
        writer.writerow(
            [
                p.sku,
                p.barcode or "",
                p.name,
                p.category.name if p.category else "",
                p.brand.name if p.brand else "",
                f"{quantize_money(p.cost_price):.2f}",
                f"{quantize_money(p.selling_price):.2f}",
                f"{quantize_money(p.discount_price):.2f}" if p.discount_price is not None else "",
                f"{quantize_money(p.tax_rate):.2f}",
                p.current_stock,
                p.minimum_stock,
                "Yes" if p.is_active else "No",
                p.description,
            ]
        )

    response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="products_export.csv"'
    return response


def export_products_xlsx(queryset):
    wb = Workbook()
    ws = wb.active
    ws.title = "Products"
    ws.append(EXPORT_HEADERS)

    for p in queryset:
        ws.append(
            [
                p.sku,
                p.barcode or "",
                p.name,
                p.category.name if p.category else "",
                p.brand.name if p.brand else "",
                float(quantize_money(p.cost_price)),
                float(quantize_money(p.selling_price)),
                float(quantize_money(p.discount_price)) if p.discount_price is not None else None,
                float(quantize_money(p.tax_rate)),
                int(p.current_stock),
                int(p.minimum_stock),
                "Yes" if p.is_active else "No",
                p.description,
            ]
        )

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="products_export.xlsx"'
    return response


def _parse_decimal(raw_val, default=None):
    if raw_val is None or str(raw_val).strip() == "":
        return default
    try:
        return quantize_money(Decimal(str(raw_val).strip()))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid decimal value '{raw_val}'")


def _parse_int(raw_val, default=0):
    if raw_val is None or str(raw_val).strip() == "":
        return default
    try:
        return int(Decimal(str(raw_val).strip()))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid integer value '{raw_val}'")


def _parse_bool(raw_val, default=True):
    if raw_val is None or str(raw_val).strip() == "":
        return default
    text = str(raw_val).strip().lower()
    if text in {"1", "true", "yes", "y", "active"}:
        return True
    if text in {"0", "false", "no", "n", "inactive"}:
        return False
    return default


def _iter_rows_from_upload(uploaded_file):
    filename = (uploaded_file.name or "").lower()
    if filename.endswith(".csv"):
        decoded = uploaded_file.read().decode("utf-8-sig")
        reader = csv.reader(StringIO(decoded))
        rows = list(reader)
        if not rows:
            return []
        headers = [str(h or "").strip().lower() for h in rows[0]]
        parsed = []
        for idx, row in enumerate(rows[1:], start=2):
            if not any(str(cell or "").strip() for cell in row):
                continue
            row_dict = {headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers))}
            parsed.append((idx, row_dict))
        return parsed

    wb = load_workbook(filename=BytesIO(uploaded_file.read()), data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h or "").strip().lower() for h in rows[0]]
    parsed = []
    for idx, row in enumerate(rows[1:], start=2):
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue
        row_dict = {headers[i]: (row[i] if i < len(row) else None) for i in range(len(headers))}
        parsed.append((idx, row_dict))
    return parsed


def _pick(row_dict, *keys):
    for key in keys:
        if key in row_dict and row_dict[key] is not None and str(row_dict[key]).strip() != "":
            return row_dict[key]
    return None


def import_products_from_file(uploaded_file):
    rows = _iter_rows_from_upload(uploaded_file)
    created_count = 0
    updated_count = 0
    errors = []

    with transaction.atomic():
        for row_num, row in rows:
            try:
                sku_raw = _pick(row, "sku", "product sku")
                name_raw = _pick(row, "name", "product name", "title")
                if not sku_raw or not name_raw:
                    raise ValueError("Both 'sku' and 'name' are required.")

                sku = str(sku_raw).strip().upper()
                name = str(name_raw).strip()
                barcode_raw = _pick(row, "barcode", "ean", "upc")
                barcode = str(barcode_raw).strip() if barcode_raw else None

                cost_price = _parse_decimal(_pick(row, "cost_price", "cost price (aed)", "cost"), Decimal("0.00"))
                selling_price = _parse_decimal(
                    _pick(row, "selling_price", "selling price (aed)", "price", "selling price"),
                    None,
                )
                if selling_price is None:
                    raise ValueError("Selling price is required.")

                discount_raw = _pick(row, "discount_price", "discount price (aed)", "discount price")
                discount_price = _parse_decimal(discount_raw, None) if discount_raw is not None else None

                tax_rate = _parse_decimal(
                    _pick(row, "tax_rate", "vat rate (%)", "vat_rate", "tax"),
                    Decimal("5.00"),
                )
                current_stock = _parse_int(_pick(row, "current_stock", "stock", "quantity"), 0)
                minimum_stock = _parse_int(
                    _pick(row, "minimum_stock", "min_stock", "reorder_level"),
                    5,
                )
                is_active = _parse_bool(_pick(row, "is_active", "active", "status"), True)
                description = str(_pick(row, "description", "notes") or "").strip()

                category = None
                cat_name = str(_pick(row, "category", "category_name") or "").strip()
                if cat_name:
                    category, _ = Category.objects.get_or_create(name=cat_name)

                brand = None
                brand_name = str(_pick(row, "brand", "brand_name") or "").strip()
                if brand_name:
                    brand, _ = Brand.objects.get_or_create(name=brand_name)

                if barcode:
                    existing_barcode = Product.objects.filter(barcode=barcode).exclude(sku=sku).first()
                    if existing_barcode:
                        raise ValueError(f"Barcode '{barcode}' is already assigned to SKU '{existing_barcode.sku}'.")

                product = Product.objects.filter(sku=sku).first()
                if product is None:
                    product = Product(sku=sku)
                    is_new = True
                else:
                    is_new = False

                product.name = name
                product.barcode = barcode
                product.category = category
                product.brand = brand
                product.description = description
                product.cost_price = cost_price
                product.selling_price = selling_price
                product.discount_price = discount_price
                product.tax_rate = tax_rate
                product.current_stock = max(0, current_stock)
                product.minimum_stock = max(0, minimum_stock)
                product.is_active = is_active
                product.save()

                if is_new:
                    created_count += 1
                else:
                    updated_count += 1

            except Exception as exc:
                errors.append(f"Row {row_num}: {exc}")

    return {
        "created": created_count,
        "updated": updated_count,
        "errors": errors,
    }