from datetime import date
from decimal import Decimal
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.expenses.models import Expense, ExpenseCategory
from apps.products.models import Product
from apps.reports.services import build_sales_and_pnl_report
from apps.sales.services import process_pos_checkout

User = get_user_model()


class ReportsAnalyticsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="rep_admin",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.admin.profile.role = RoleChoices.ADMIN
        self.admin.profile.save()
        self.client.login(username="rep_admin", password="StrongPassword123!")

        self.product = Product.objects.create(
            name="Espresso Beans 1kg",
            sku="ESP-100",
            cost_price=Decimal("30.00"),
            selling_price=Decimal("50.00"),
            tax_rate=Decimal("5.00"),
            current_stock=15,
            minimum_stock=5,
        )
        self.cat = ExpenseCategory.objects.create(name="Supplies")
        Expense.objects.create(
            title="Cup Lids",
            category=self.cat,
            amount=Decimal("10.00"),
            expense_date=date.today(),
        )

        # Sale: 2 * 50.00 = 100.00; VAT = 5.00; line_total = 105.00; COGS = 2 * 30.00 = 60.00
        # Gross profit = 105.00 - 60.00 = 45.00; Expenses = 10.00; Net profit = 35.00
        process_pos_checkout(
            items_payload=[{"product_id": self.product.pk, "quantity": 2, "item_discount": "0.00"}],
            payments_payload=[{"method": "cash", "amount": "105.00"}],
            cashier=self.admin,
            checkout_token=str(uuid.uuid4()),
        )

    def test_pnl_calculation_and_csv_export(self):
        today = date.today()
        report = build_sales_and_pnl_report(today, today)
        self.assertEqual(report["revenue"], Decimal("105.00"))
        self.assertEqual(report["gross_profit"], Decimal("45.00"))
        self.assertEqual(report["total_expenses"], Decimal("10.00"))
        self.assertEqual(report["net_profit"], Decimal("35.00"))

        csv_resp = self.client.get(reverse("reports:sales_report") + "?format=csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp["Content-Type"])