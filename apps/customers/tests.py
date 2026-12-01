import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices
from apps.customers.models import Customer

User = get_user_model()


class CustomerManagementTests(TestCase):
    def setUp(self):
        self.cashier = User.objects.create_user(
            username="cust_cashier",
            password="StrongPassword123!",
        )
        self.cashier.profile.role = RoleChoices.CASHIER
        self.cashier.profile.save()
        self.client.login(username="cust_cashier", password="StrongPassword123!")

    def test_cashier_can_register_and_search_customer_via_ui_and_api(self):
        resp = self.client.post(
            reverse("customers:customer_create"),
            {
                "full_name": "Tariq Al Mansoori",
                "phone": "+971 50 555 1234",
                "email": "tariq@example.ae",
                "address": "Al Reem Island, Abu Dhabi",
                "is_active": "on",
            },
        )
        self.assertEqual(resp.status_code, 302)
        cust = Customer.objects.get(phone="+971505551234")
        self.assertEqual(cust.full_name, "Tariq Al Mansoori")

        api_resp = self.client.post(
            reverse("customers:customer_quick_create_api"),
            data=json.dumps({"full_name": "Noura Al Kaabi", "phone": "0509998877"}),
            content_type="application/json",
        )
        self.assertEqual(api_resp.status_code, 201)
        self.assertTrue(api_resp.json()["ok"])

        search_resp = self.client.get(reverse("customers:customer_search_api"), {"q": "050999"})
        self.assertEqual(len(search_resp.json()["customers"]), 1)