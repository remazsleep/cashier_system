from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.inventory.models import MovementType, PurchaseOrder, StockMovement
from apps.inventory.services import (
    StockMovementError,
    create_and_receive_purchase_order,
    record_stock_movement,
)
from apps.products.models import Product

User = get_user_model()


class InventoryManagementTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="inv_admin",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.admin.profile.role = RoleChoices.ADMIN
        self.admin.profile.save()
        self.client.login(username="inv_admin", password="StrongPassword123!")

        self.product = Product.objects.create(
            name="Arabic Coffee 250g",
            sku="COF-250",
            cost_price=Decimal("10.00"),
            selling_price=Decimal("22.00"),
            current_stock=10,
            minimum_stock=4,
        )

    def test_stock_in_stock_out_and_negative_stock_prevention(self):
        mv_in = record_stock_movement(
            product=self.product,
            movement_type=MovementType.STOCK_IN,
            quantity_input=5,
            user=self.admin,
            reference="IN-100",
        )
        self.assertEqual(mv_in.previous_quantity, 10)
        self.assertEqual(mv_in.new_quantity, 15)

        mv_out = record_stock_movement(
            product=self.product,
            movement_type=MovementType.STOCK_OUT,
            quantity_input=3,
            user=self.admin,
            reference="OUT-100",
        )
        self.assertEqual(mv_out.new_quantity, 12)

        with self.assertRaises(StockMovementError):
            record_stock_movement(
                product=self.product,
                movement_type=MovementType.STOCK_OUT,
                quantity_input=50,
                user=self.admin,
            )

        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, 12)
        self.assertEqual(StockMovement.objects.filter(product=self.product).count(), 2)

    def test_purchase_order_updates_stock_and_unit_cost(self):
        po = create_and_receive_purchase_order(
            reference_number="PO-2026-01",
            supplier_name="Gulf Roasters LLC",
            purchase_date=date(2026, 12, 1),
            items_data=[
                {
                    "product": self.product,
                    "quantity": 10,
                    "unit_cost": Decimal("12.50"),
                }
            ],
            user=self.admin,
        )
        self.assertEqual(po.reference_number, "PO-2026-01")
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, 20)
        self.assertEqual(self.product.cost_price, Decimal("12.50"))

        resp = self.client.get(reverse("inventory:valuation_report"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "COF-250")