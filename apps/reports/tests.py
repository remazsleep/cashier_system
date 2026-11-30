from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices

User = get_user_model()


class AdminDashboardTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="dash_admin",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.admin.profile.role = RoleChoices.ADMIN
        self.admin.profile.save()

        self.cashier = User.objects.create_user(
            username="dash_cashier",
            password="StrongPassword123!",
        )
        self.cashier.profile.role = RoleChoices.CASHIER
        self.cashier.profile.save()

    def test_admin_dashboard_renders_all_kpi_cards_and_charts(self):
        self.client.login(username="dash_admin", password="StrongPassword123!")
        response = self.client.get(reverse("core:admin_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Total Sales Today")
        self.assertContains(response, "Total Sales This Month")
        self.assertContains(response, "Gross Profit")
        self.assertContains(response, "dailySalesChart")
        self.assertContains(response, "revenueVsExpensesChart")

    def test_admin_dashboard_api_returns_real_structure_for_presets(self):
        self.client.login(username="dash_admin", password="StrongPassword123!")
        response = self.client.get(
            reverse("reports:admin_dashboard_api"),
            {"preset": "last_7_days"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["filters"]["preset"], "last_7_days")
        self.assertEqual(len(data["charts"]["daily_sales"]["labels"]), 7)
        self.assertEqual(data["kpis"]["active_cashiers"], 1)

    def test_cashier_blocked_from_admin_dashboard_api(self):
        self.client.login(username="dash_cashier", password="StrongPassword123!")
        response = self.client.get(reverse("reports:admin_dashboard_api"))
        self.assertEqual(response.status_code, 403)