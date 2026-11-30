from django.conf import settings
from django.contrib.auth.models import Group
from django.db import models

from apps.core.models import TimeStampedModel


class RoleChoices(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Admin"
    ADMIN = "admin", "Admin"
    MANAGER = "manager", "Manager"
    CASHIER = "cashier", "Cashier"


ROLE_GROUP_NAMES = {
    RoleChoices.SUPER_ADMIN: "Super Admin",
    RoleChoices.ADMIN: "Admin",
    RoleChoices.MANAGER: "Manager",
    RoleChoices.CASHIER: "Cashier",
}


class SystemPermissionRegistry(models.Model):
    """
    Holds custom system-wide permissions attached to a synthetic content type
    so administrators can assign granular permissions to groups or users.
    """

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ("access_admin_dashboard", "Can access admin dashboard"),
            ("access_cashier_pos", "Can access cashier POS dashboard"),
            ("apply_pos_discount", "Can apply discounts in POS"),
            ("refund_sale", "Can refund completed sales"),
            ("cancel_sale", "Can cancel sales"),
            ("manage_inventory", "Can manage stock movements and adjustments"),
            ("allow_negative_stock", "Can allow negative stock on movements"),
            ("manage_users_roles", "Can create/edit users and assign roles/permissions"),
            ("manage_cash_registers", "Can view and manage all cash register sessions"),
            ("view_financial_reports", "Can view financial and profit reports"),
            ("manage_expenses", "Can create and manage store expenses"),
            ("manage_system_settings", "Can configure system settings"),
        ]


class UserProfile(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(
        max_length=20,
        choices=RoleChoices.choices,
        default=RoleChoices.CASHIER,
        db_index=True,
    )
    employee_code = models.CharField(max_length=30, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    is_active_cashier = models.BooleanField(default=False)

    class Meta:
        verbose_name = "User Profile"
        verbose_name_plural = "User Profiles"

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    def sync_role_group(self):
        group_name = ROLE_GROUP_NAMES.get(self.role)
        if not group_name:
            return
        target_group, _ = Group.objects.get_or_create(name=group_name)
        managed_group_names = set(ROLE_GROUP_NAMES.values())
        existing_role_groups = self.user.groups.filter(name__in=managed_group_names)
        self.user.groups.remove(*existing_role_groups)
        self.user.groups.add(target_group)

        if self.role in {RoleChoices.SUPER_ADMIN, RoleChoices.ADMIN, RoleChoices.MANAGER}:
            if not self.user.is_staff:
                self.user.is_staff = True
                self.user.save(update_fields=["is_staff"])
        if self.role == RoleChoices.SUPER_ADMIN and not self.user.is_superuser:
            self.user.is_superuser = True
            self.user.save(update_fields=["is_superuser"])