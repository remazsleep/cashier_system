from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_migrate, post_save
from django.dispatch import receiver

from apps.accounts.models import ROLE_GROUP_NAMES, RoleChoices, SystemPermissionRegistry, UserProfile


def ensure_roles_and_permissions():
    content_type = ContentType.objects.get_for_model(SystemPermissionRegistry)
    all_perms = {
        p.codename: p for p in Permission.objects.filter(content_type=content_type)
    }

    super_admin_group, _ = Group.objects.get_or_create(name=ROLE_GROUP_NAMES[RoleChoices.SUPER_ADMIN])
    admin_group, _ = Group.objects.get_or_create(name=ROLE_GROUP_NAMES[RoleChoices.ADMIN])
    manager_group, _ = Group.objects.get_or_create(name=ROLE_GROUP_NAMES[RoleChoices.MANAGER])
    cashier_group, _ = Group.objects.get_or_create(name=ROLE_GROUP_NAMES[RoleChoices.CASHIER])

    super_admin_group.permissions.set(list(all_perms.values()))
    admin_group.permissions.set(list(all_perms.values()))

    manager_codenames = [
        "access_admin_dashboard",
        "access_cashier_pos",
        "apply_pos_discount",
        "refund_sale",
        "cancel_sale",
        "manage_inventory",
        "manage_cash_registers",
        "view_financial_reports",
        "manage_expenses",
    ]
    manager_group.permissions.set(
        [all_perms[code] for code in manager_codenames if code in all_perms]
    )

    cashier_codenames = [
        "access_cashier_pos",
    ]
    cashier_group.permissions.set(
        [all_perms[code] for code in cashier_codenames if code in all_perms]
    )


@receiver(post_migrate)
def provision_rbac_on_migrate(sender, **kwargs):
    if sender and sender.name == "apps.accounts":
        ensure_roles_and_permissions()


@receiver(post_save, sender=get_user_model())
def create_or_sync_user_profile(sender, instance, created, **kwargs):
    if created:
        default_role = RoleChoices.SUPER_ADMIN if instance.is_superuser else RoleChoices.CASHIER
        profile = UserProfile.objects.create(
            user=instance,
            role=default_role,
            is_active_cashier=(default_role == RoleChoices.CASHIER),
        )
        profile.sync_role_group()
    else:
        profile, _ = UserProfile.objects.get_or_create(user=instance)
        if instance.is_superuser and profile.role != RoleChoices.SUPER_ADMIN:
            profile.role = RoleChoices.SUPER_ADMIN
            profile.save(update_fields=["role"])
        profile.sync_role_group()