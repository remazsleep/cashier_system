from decimal import Decimal
from django.test import TestCase
from django.urls import reverse

from apps.core.models import SystemSetting
from apps.core.utils import calculate_vat_amount, quantize_money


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

    def test_ui_preview_renders_base_layout(self):
        response = self.client.get(reverse("core:ui_preview"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "bootstrap@5.3.3")
        self.assertContains(response, "pos-theme.css")
        self.assertContains(response, "UI Foundation &amp; Layout Shell")