from django.conf import settings

from apps.accounts.permissions import get_user_role, is_admin_user, is_cashier_user, user_has_custom_perm
from apps.core.models import SystemSetting


def pos_ui_context(request):
    system_setting = SystemSetting.get_solo()
    user = getattr(request, "user", None)
    is_authenticated = bool(user and getattr(user, "is_authenticated", False))
    role = get_user_role(user) if is_authenticated else None
    admin_access = is_admin_user(user) if is_authenticated else False
    cashier_access = is_cashier_user(user) if is_authenticated else False

    return {
        "system_setting": system_setting,
        "currency_code": system_setting.currency_code or settings.POS_CURRENCY_CODE,
        "currency_symbol": system_setting.currency_symbol or settings.POS_CURRENCY_SYMBOL,
        "default_vat_rate": system_setting.default_vat_rate,
        "pos_is_authenticated": is_authenticated,
        "pos_user_role": role,
        "pos_show_admin_nav": admin_access,
        "pos_show_cashier_nav": cashier_access,
        "pos_can_access_pos": is_authenticated and (
            cashier_access or admin_access or user_has_custom_perm(user, "access_cashier_pos")
        ),
        "pos_can_apply_discount": is_authenticated and user_has_custom_perm(user, "apply_pos_discount"),
        "pos_can_refund_sale": is_authenticated and user_has_custom_perm(user, "refund_sale"),
        "pos_can_cancel_sale": is_authenticated and user_has_custom_perm(user, "cancel_sale"),
        "pos_can_manage_users": is_authenticated and user_has_custom_perm(user, "manage_users_roles"),
        "pos_can_manage_settings": is_authenticated and user_has_custom_perm(user, "manage_system_settings"),
    }