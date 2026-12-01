from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.expenses.models import Expense, ExpenseCategory, ExpensePaymentMethod

User = get_user_model()


class ExpensesManagementTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="exp_admin",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.admin.profile.role = RoleChoices.ADMIN
        self.admin.profile.save()
        self.client.login(username="exp_admin", password="StrongPassword123!")

        self.category = ExpenseCategory.objects.create(name="Utilities")

    def test_create_filter_and_report_expenses(self):
        resp = self.client.post(
            reverse("expenses:expense_create"),
            {
                "title": "Electricity & Water Bill",
                "category": self.category.pk,
                "amount": "450.00",
                "expense_date": date(2026, 12, 1).isoformat(),
                "payment_method": ExpensePaymentMethod.BANK_TRANSFER,
                "reference": "BILL-901",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Expense.objects.count(), 1)

        report_resp = self.client.get(reverse("expenses:expense_report"))
        self.assertEqual(report_resp.status_code, 200)
        self.assertContains(report_resp, "Utilities")
        self.assertContains(report_resp, "450.00")