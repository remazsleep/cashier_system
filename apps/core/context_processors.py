from django.conf import settings

from apps.core.models import SystemSetting


def pos_ui_context(request):
    system_setting = SystemSetting.get_solo()
    user = getattr(request, "user", None)
    is_authenticated = bool(user and getattr(user, "is_authenticated", False))
    is_staff = bool(is_authenticated and getattr(user, "is_staff", False))
    is_superuser = bool(is_authenticated and getattr(user, "is_superuser", False))

    show_admin_nav = is_superuser or is_staff
    show_cashier_nav = is_authenticated and not show_admin_nav

    return {
        "system_setting": system_setting,
        "currency_code": system_setting.currency_code or settings.POS_CURRENCY_CODE,
        "currency_symbol": system_setting.currency_symbol or settings.POS_CURRENCY_SYMBOL,
        "default_vat_rate": system_setting.default_vat_rate,
        "pos_is_authenticated": is_authenticated,
        "pos_show_admin_nav": show_admin_nav,
        "pos_show_cashier_nav": show_cashier_nav,
    }