from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.core.models import SystemSetting
from apps.core.utils import calculate_vat_amount, quantize_money

User = get_user_model()


class CoreDatabaseAndUtilsTests(TestCase):
    def test_health_endpoint_checks_postgresql(self):
        response = self.client.get(reverse("core:health_check"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["db_connected"])
        self.assertEqual(payload["timezone"], "Asia/Dubai")
        self.assertEqual(payload["currency"], "AED")

    def test_system_setting_singleton_and_vat_math(self):
        setting = SystemSetting.get_solo()
        self.assertEqual(setting.currency_code, "AED")
        self.assertEqual(setting.default_vat_rate, Decimal("5.00"))
        self.assertEqual(quantize_money("19.995"), Decimal("20.00"))
        self.assertEqual(calculate_vat_amount(Decimal("100.00"), Decimal("5.00")), Decimal("5.00"))

    def test_ui_preview_renders_for_authenticated_admin(self):
        admin = User.objects.create_user(
            username="core_admin",
            password="StrongPassword123!",
            is_staff=True,
        )
        admin.profile.role = RoleChoices.ADMIN
        admin.profile.save()
        self.client.login(username="core_admin", password="StrongPassword123!")
        response = self.client.get(reverse("core:admin_dashboard_shell"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "bootstrap@5.3.3")
        self.assertContains(response, "pos-theme.css")