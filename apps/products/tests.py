from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.products.models import Brand, Category, Product

User = get_user_model()


class ProductAndCategoryManagementTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="prod_admin",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.admin.profile.role = RoleChoices.ADMIN
        self.admin.profile.save()
        self.client.login(username="prod_admin", password="StrongPassword123!")

        self.category = Category.objects.create(name="Beverages")
        self.brand = Brand.objects.create(name="Oasis")

    def test_create_product_and_prevent_duplicate_sku_or_barcode(self):
        p1 = Product.objects.create(
            name="Mineral Water 500ml",
            sku="wat-500",
            barcode="629100000001",
            category=self.category,
            brand=self.brand,
            cost_price=Decimal("0.50"),
            selling_price=Decimal("1.50"),
            tax_rate=Decimal("5.00"),
            current_stock=20,
            minimum_stock=5,
        )
        self.assertEqual(p1.sku, "WAT-500")
        self.assertEqual(p1.stock_status, "in_stock")

        resp = self.client.post(
            reverse("products:product_create"),
            {
                "name": "Duplicate SKU Water",
                "sku": "WAT-500",
                "barcode": "629100000002",
                "category": self.category.pk,
                "brand": self.brand.pk,
                "cost_price": "0.50",
                "selling_price": "1.50",
                "tax_rate": "5.00",
                "current_stock": "10",
                "minimum_stock": "5",
                "is_active": "on",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "A product with this SKU already exists.")

    def test_soft_delete_deactivates_product_without_hard_deleting(self):
        p = Product.objects.create(
            name="Sparkling Water",
            sku="SPK-330",
            cost_price=Decimal("1.00"),
            selling_price=Decimal("2.50"),
            current_stock=2,
            minimum_stock=5,
        )
        self.assertTrue(p.is_low_stock)
        self.assertEqual(p.stock_status, "low_stock")

        resp = self.client.post(reverse("products:product_soft_delete", args=[p.pk]))
        self.assertEqual(resp.status_code, 302)
        p.refresh_from_db()
        self.assertFalse(p.is_active)
        self.assertTrue(Product.objects.filter(pk=p.pk).exists())

    def test_csv_export_and_import(self):
        Product.objects.create(
            name="Green Tea",
            sku="TEA-01",
            barcode="629100000099",
            category=self.category,
            brand=self.brand,
            cost_price=Decimal("4.00"),
            selling_price=Decimal("8.00"),
            tax_rate=Decimal("5.00"),
            current_stock=12,
            minimum_stock=4,
        )
        export_resp = self.client.get(reverse("products:product_list"), {"export": "csv"})
        self.assertEqual(export_resp.status_code, 200)
        self.assertIn("text/csv", export_resp["Content-Type"])
        self.assertContains(export_resp, "TEA-01")

        csv_payload = (
            "sku,barcode,name,category,brand,cost_price,selling_price,tax_rate,current_stock,minimum_stock\n"
            "JUI-01,629100000111,Orange Juice,Beverages,Oasis,3.00,6.50,5.00,15,5\n"
        ).encode("utf-8")
        upload = SimpleUploadedFile("products.csv", csv_payload, content_type="text/csv")
        import_resp = self.client.post(reverse("products:product_import"), {"file": upload})
        self.assertEqual(import_resp.status_code, 302)
        self.assertTrue(Product.objects.filter(sku="JUI-01", name="Orange Juice").exists())