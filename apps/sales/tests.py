from decimal import Decimal
import json
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.customers.models import Customer
from apps.inventory.models import MovementType, StockMovement
from apps.products.models import Product
from apps.sales.models import Sale
from apps.sales.services import CheckoutError, process_pos_checkout

User = get_user_model()


class CheckoutAndInvoiceTests(TestCase):
    def setUp(self):
        self.cashier = User.objects.create_user(
            username="checkout_cashier",
            password="StrongPassword123!",
        )
        self.cashier.profile.role = RoleChoices.CASHIER
        self.cashier.profile.save()
        self.client.login(username="checkout_cashier", password="StrongPassword123!")

        self.customer = Customer.objects.create(
            full_name="Layla Al Suwaidi",
            phone="+971504443322",
        )
        self.product = Product.objects.create(
            name="Karak Tea Pack",
            sku="TEA-010",
            cost_price=Decimal("8.00"),
            selling_price=Decimal("20.00"),
            tax_rate=Decimal("5.00"),
            current_stock=10,
            minimum_stock=2,
        )

    def test_checkout_deducts_stock_creates_movement_updates_customer_and_is_idempotent(self):
        token = str(uuid.uuid4())
        sale1, created1 = process_pos_checkout(
            items_payload=[{"product_id": self.product.pk, "quantity": 2, "item_discount": "0.00"}],
            payments_payload=[{"method": "cash", "amount": "50.00"}],
            customer_id=self.customer.pk,
            cashier=self.cashier,
            checkout_token=token,
        )
        self.assertTrue(created1)
        # 2 * 20.00 = 40.00; 5% VAT = 2.00; grand_total = 42.00; paid = 50.00; change = 8.00
        self.assertEqual(sale1.grand_total, Decimal("42.00"))
        self.assertEqual(sale1.change_amount, Decimal("8.00"))

        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, 8)

        mv = StockMovement.objects.get(product=self.product, reference=sale1.invoice_number)
        self.assertEqual(mv.movement_type, MovementType.SALE)
        self.assertEqual(mv.quantity, -2)

        self.customer.refresh_from_db()
        self.assertEqual(self.customer.total_purchases, 1)
        self.assertEqual(self.customer.total_spending, Decimal("42.00"))

        # Replay same checkout_token -> idempotent return, no extra stock deduction
        sale2, created2 = process_pos_checkout(
            items_payload=[{"product_id": self.product.pk, "quantity": 2, "item_discount": "0.00"}],
            payments_payload=[{"method": "cash", "amount": "50.00"}],
            customer_id=self.customer.pk,
            cashier=self.cashier,
            checkout_token=token,
        )
        self.assertFalse(created2)
        self.assertEqual(sale1.pk, sale2.pk)
        self.assertEqual(Sale.objects.count(), 1)

        receipt_resp = self.client.get(reverse("sales:sale_receipt", args=[sale1.pk]))
        self.assertEqual(receipt_resp.status_code, 200)
        self.assertContains(receipt_resp, sale1.invoice_number)

    def test_checkout_rejects_insufficient_stock_atomically(self):
        with self.assertRaises(CheckoutError):
            process_pos_checkout(
                items_payload=[{"product_id": self.product.pk, "quantity": 99, "item_discount": "0.00"}],
                payments_payload=[{"method": "card", "amount": "2500.00"}],
                cashier=self.cashier,
                checkout_token=str(uuid.uuid4()),
            )

        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, 10)
        self.assertEqual(Sale.objects.count(), 0)