from decimal import Decimal
import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.products.models import Product

User = get_user_model()


class PosInterfaceAndCartTests(TestCase):
    def setUp(self):
        self.cashier = User.objects.create_user(
            username="pos_cashier",
            password="StrongPassword123!",
        )
        self.cashier.profile.role = RoleChoices.CASHIER
        self.cashier.profile.save()

        self.admin = User.objects.create_user(
            username="pos_admin",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.admin.profile.role = RoleChoices.ADMIN
        self.admin.profile.save()

        self.product = Product.objects.create(
            name="Fresh Dates Box",
            sku="DAT-500",
            barcode="629100000777",
            cost_price=Decimal("15.00"),
            selling_price=Decimal("30.00"),
            tax_rate=Decimal("5.00"),
            current_stock=10,
            minimum_stock=2,
        )

    def test_pos_terminal_renders_and_barcode_lookup_works(self):
        self.client.login(username="pos_cashier", password="StrongPassword123!")
        resp = self.client.get(reverse("cashier:pos_terminal"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "posBarcodeInput")
        self.assertContains(resp, "DAT-500")

        barcode_resp = self.client.get(
            reverse("cashier:pos_barcode_lookup_api"),
            {"barcode": "629100000777"},
        )
        self.assertEqual(barcode_resp.status_code, 200)
        self.assertEqual(barcode_resp.json()["product"]["sku"], "DAT-500")

    def test_cart_preview_enforces_discount_permission_and_calculates_vat(self):
        # Cashier without discount permission cannot apply discount
        self.client.login(username="pos_cashier", password="StrongPassword123!")
        denied_resp = self.client.post(
            reverse("cashier:pos_cart_preview_api"),
            data=json.dumps(
                {
                    "items": [{"product_id": self.product.pk, "quantity": 2, "item_discount": "5.00"}],
                    "order_discount": "0.00",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(denied_resp.status_code, 400)

        # Admin with discount permission gets exact Decimal VAT calculation
        self.client.login(username="pos_admin", password="StrongPassword123!")
        ok_resp = self.client.post(
            reverse("cashier:pos_cart_preview_api"),
            data=json.dumps(
                {
                    "items": [{"product_id": self.product.pk, "quantity": 2, "item_discount": "10.00"}],
                    "order_discount": "0.00",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(ok_resp.status_code, 200)
        totals = ok_resp.json()["totals"]
        # 2 * 30.00 = 60.00; - 10.00 discount = 50.00 taxable; 5% VAT = 2.50; grand total = 52.50
        self.assertEqual(totals["subtotal"], "60.00")
        self.assertEqual(totals["total_discount"], "10.00")
        self.assertEqual(totals["tax_total"], "2.50")
        self.assertEqual(totals["grand_total"], "52.50")