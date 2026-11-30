from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required
from apps.products.forms import BrandForm, CategoryForm, ProductForm, ProductImportForm
from apps.products.io_utils import (
    export_products_csv,
    export_products_xlsx,
    import_products_from_file,
)
from apps.products.models import Brand, Category, Product


def _get_filtered_products(request):
    qs = Product.objects.select_related("category", "brand").all()

    search_q = (request.GET.get("q") or "").strip()
    category_id = (request.GET.get("category") or "").strip()
    brand_id = (request.GET.get("brand") or "").strip()
    stock_filter = (request.GET.get("stock") or "").strip()
    active_filter = (request.GET.get("active") or "active").strip()
    sort_by = (request.GET.get("sort") or "name").strip()

    if active_filter == "active":
        qs = qs.filter(is_active=True)
    elif active_filter == "inactive":
        qs = qs.filter(is_active=False)

    if search_q:
        qs = qs.filter(
            Q(name__icontains=search_q)
            | Q(sku__icontains=search_q)
            | Q(barcode__icontains=search_q)
        )

    if category_id.isdigit():
        qs = qs.filter(category_id=int(category_id))

    if brand_id.isdigit():
        qs = qs.filter(brand_id=int(brand_id))

    if stock_filter == "low_stock":
        qs = qs.filter(current_stock__gt=0, current_stock__lte=F("minimum_stock"))
    elif stock_filter == "out_of_stock":
        qs = qs.filter(current_stock__lte=0)
    elif stock_filter == "in_stock":
        qs = qs.filter(current_stock__gt=F("minimum_stock"))

    sort_map = {
        "name": "name",
        "-name": "-name",
        "sku": "sku",
        "-sku": "-sku",
        "price": "selling_price",
        "-price": "-selling_price",
        "stock": "current_stock",
        "-stock": "-current_stock",
        "newest": "-created_at",
    }
    qs = qs.order_by(sort_map.get(sort_by, "name"))
    return qs


@admin_required
def product_list(request):
    export_format = (request.GET.get("export") or "").strip().lower()
    filtered_qs = _get_filtered_products(request)

    if export_format == "csv":
        return export_products_csv(filtered_qs)
    if export_format == "xlsx":
        return export_products_xlsx(filtered_qs)

    import_form = ProductImportForm()
    paginator = Paginator(filtered_qs, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    low_stock_count = Product.objects.filter(
        is_active=True, current_stock__lte=F("minimum_stock")
    ).count()

    return render(
        request,
        "products/product_list.html",
        {
            "page_title": "Products",
            "active_nav": "products",
            "breadcrumbs": [
                {"label": "Administration", "url": "/admin-dashboard/"},
                {"label": "Products", "url": ""},
            ],
            "page_obj": page_obj,
            "categories": Category.objects.filter(is_active=True).order_by("name"),
            "brands": Brand.objects.filter(is_active=True).order_by("name"),
            "import_form": import_form,
            "low_stock_count": low_stock_count,
            "filters": {
                "q": request.GET.get("q", ""),
                "category": request.GET.get("category", ""),
                "brand": request.GET.get("brand", ""),
                "stock": request.GET.get("stock", ""),
                "active": request.GET.get("active", "active"),
                "sort": request.GET.get("sort", "name"),
            },
        },
    )


@admin_required
def product_create(request):
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save()
            messages.success(request, f"Product '{product.name}' ({product.sku}) created.")
            return redirect("products:product_detail", pk=product.pk)
        messages.error(request, "Please fix the validation errors below.")
    else:
        form = ProductForm()

    return render(
        request,
        "products/product_form.html",
        {
            "page_title": "Add Product",
            "active_nav": "products",
            "form": form,
            "is_edit": False,
            "breadcrumbs": [
                {"label": "Products", "url": "/products/"},
                {"label": "Add Product", "url": ""},
            ],
        },
    )


@admin_required
def product_detail(request, pk):
    product = get_object_or_404(Product.objects.select_related("category", "brand"), pk=pk)
    return render(
        request,
        "products/product_detail.html",
        {
            "page_title": f"Product: {product.name}",
            "active_nav": "products",
            "product": product,
            "breadcrumbs": [
                {"label": "Products", "url": "/products/"},
                {"label": product.sku, "url": ""},
            ],
        },
    )


@admin_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Product '{updated.name}' updated.")
            return redirect("products:product_detail", pk=updated.pk)
        messages.error(request, "Please fix the validation errors below.")
    else:
        form = ProductForm(instance=product)

    return render(
        request,
        "products/product_form.html",
        {
            "page_title": f"Edit {product.name}",
            "active_nav": "products",
            "form": form,
            "product": product,
            "is_edit": True,
            "breadcrumbs": [
                {"label": "Products", "url": "/products/"},
                {"label": product.sku, "url": f"/products/{product.pk}/"},
                {"label": "Edit", "url": ""},
            ],
        },
    )


@require_POST
@admin_required
def product_soft_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.soft_delete()
    messages.warning(
        request,
        f"Product '{product.name}' ({product.sku}) has been deactivated to preserve sales history.",
    )
    return redirect("products:product_list")


@require_POST
@admin_required
def product_import(request):
    form = ProductImportForm(request.POST, request.FILES)
    if form.is_valid():
        summary = import_products_from_file(form.cleaned_data["file"])
        messages.success(
            request,
            f"Import finished: {summary['created']} created, {summary['updated']} updated.",
        )
        for err in summary["errors"][:10]:
            messages.error(request, err)
        if len(summary["errors"]) > 10:
            messages.warning(
                request,
                f"{len(summary['errors']) - 10} additional row errors were omitted.",
            )
    else:
        messages.error(request, "Invalid import file. Please upload a valid .xlsx or .csv file.")
    return redirect("products:product_list")


@admin_required
def category_list(request):
    categories = Category.objects.order_by("name")
    return render(
        request,
        "products/category_list.html",
        {
            "page_title": "Categories",
            "active_nav": "categories",
            "categories": categories,
            "breadcrumbs": [
                {"label": "Products", "url": "/products/"},
                {"label": "Categories", "url": ""},
            ],
        },
    )


@admin_required
def category_create(request):
    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            cat = form.save()
            messages.success(request, f"Category '{cat.name}' saved.")
            return redirect("products:category_list")
    else:
        form = CategoryForm()

    return render(
        request,
        "products/category_form.html",
        {
            "page_title": "Add Category",
            "active_nav": "categories",
            "form": form,
            "breadcrumbs": [
                {"label": "Categories", "url": "/products/categories/"},
                {"label": "Add", "url": ""},
            ],
        },
    )


@admin_required
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == "POST":
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            cat = form.save()
            messages.success(request, f"Category '{cat.name}' updated.")
            return redirect("products:category_list")
    else:
        form = CategoryForm(instance=category)

    return render(
        request,
        "products/category_form.html",
        {
            "page_title": f"Edit Category: {category.name}",
            "active_nav": "categories",
            "form": form,
            "breadcrumbs": [
                {"label": "Categories", "url": "/products/categories/"},
                {"label": "Edit", "url": ""},
            ],
        },
    )


@admin_required
def brand_list(request):
    brands = Brand.objects.order_by("name")
    return render(
        request,
        "products/brand_list.html",
        {
            "page_title": "Brands",
            "active_nav": "brands",
            "brands": brands,
            "breadcrumbs": [
                {"label": "Products", "url": "/products/"},
                {"label": "Brands", "url": ""},
            ],
        },
    )


@admin_required
def brand_create(request):
    if request.method == "POST":
        form = BrandForm(request.POST)
        if form.is_valid():
            brand = form.save()
            messages.success(request, f"Brand '{brand.name}' saved.")
            return redirect("products:brand_list")
    else:
        form = BrandForm()

    return render(
        request,
        "products/brand_form.html",
        {
            "page_title": "Add Brand",
            "active_nav": "brands",
            "form": form,
            "breadcrumbs": [
                {"label": "Brands", "url": "/products/brands/"},
                {"label": "Add", "url": ""},
            ],
        },
    )


@admin_required
def brand_edit(request, pk):
    brand = get_object_or_404(Brand, pk=pk)
    if request.method == "POST":
        form = BrandForm(request.POST, instance=brand)
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Brand '{updated.name}' updated.")
            return redirect("products:brand_list")
    else:
        form = BrandForm(instance=brand)

    return render(
        request,
        "products/brand_form.html",
        {
            "page_title": f"Edit Brand: {brand.name}",
            "active_nav": "brands",
            "form": form,
            "breadcrumbs": [
                {"label": "Brands", "url": "/products/brands/"},
                {"label": "Edit", "url": ""},
            ],
        },
    )