from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import RoleChoices, SystemPermissionRegistry
from apps.accounts.signals import ensure_roles_and_permissions

User = get_user_model()


class AuthenticationAndRBACTests(TestCase):
    def setUp(self):
        ensure_roles_and_permissions()
        self.cashier_user = User.objects.create_user(
            username="cashier_ali",
            password="StrongPassword123!",
        )
        self.cashier_user.profile.role = RoleChoices.CASHIER
        self.cashier_user.profile.save()
        self.cashier_user.profile.sync_role_group()

        self.admin_user = User.objects.create_user(
            username="admin_sara",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.admin_user.profile.role = RoleChoices.ADMIN
        self.admin_user.profile.save()
        self.admin_user.profile.sync_role_group()

    def test_unauthenticated_root_redirects_to_login(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_cashier_cannot_access_admin_dashboard_url_directly(self):
        self.client.login(username="cashier_ali", password="StrongPassword123!")
        response = self.client.get(reverse("core:admin_dashboard_shell"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Access Denied (403)", status_code=403)

    def test_cashier_can_access_pos_shell_and_sees_cashier_nav_only(self):
        self.client.login(username="cashier_ali", password="StrongPassword123!")
        response = self.client.get(reverse("core:cashier_pos_shell"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "POS / New Sale")
        self.assertNotContains(response, "Users &amp; Permissions")

    def test_admin_can_access_admin_dashboard_and_custom_permission_works(self):
        self.client.login(username="admin_sara", password="StrongPassword123!")
        response = self.client.get(reverse("core:admin_dashboard_shell"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Administration")

        ct = ContentType.objects.get_for_model(SystemPermissionRegistry)
        discount_perm = Permission.objects.get(content_type=ct, codename="apply_pos_discount")
        self.cashier_user.user_permissions.add(discount_perm)
        refreshed = User.objects.get(pk=self.cashier_user.pk)
        self.assertTrue(refreshed.has_perm("accounts.apply_pos_discount"))