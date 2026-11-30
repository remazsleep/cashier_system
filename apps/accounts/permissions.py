from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from apps.accounts.models import RoleChoices


def get_user_role(user):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return RoleChoices.SUPER_ADMIN
    profile = getattr(user, "profile", None)
    if profile and profile.role:
        return profile.role
    if user.is_staff:
        return RoleChoices.ADMIN
    return RoleChoices.CASHIER


def is_admin_user(user):
    if not user or not user.is_authenticated:
        return False
    return get_user_role(user) in {
        RoleChoices.SUPER_ADMIN,
        RoleChoices.ADMIN,
        RoleChoices.MANAGER,
    }


def is_cashier_user(user):
    if not user or not user.is_authenticated:
        return False
    return get_user_role(user) == RoleChoices.CASHIER


def user_has_custom_perm(user, perm_codename):
    """
    Checks either 'apps.accounts.<codename>' or '<codename>' on user permissions/groups.
    Admins/Super Admins have full system access unless explicitly restricted;
    Managers and Cashiers respect explicit group/user permissions.
    """
    if not user or not user.is_authenticated:
        return False
    role = get_user_role(user)
    if role in {RoleChoices.SUPER_ADMIN, RoleChoices.ADMIN}:
        return True
    full_perm = perm_codename if "." in perm_codename else f"accounts.{perm_codename}"
    return user.has_perm(full_perm)


def admin_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if is_admin_user(request.user):
            return view_func(request, *args, **kwargs)
        raise PermissionDenied("Administrator or Manager privileges are required.")

    return _wrapped


def cashier_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if is_cashier_user(request.user) or is_admin_user(request.user):
            return view_func(request, *args, **kwargs)
        raise PermissionDenied("Cashier access is required.")

    return _wrapped


def custom_permission_required(perm_codename):
    def _decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            if user_has_custom_perm(request.user, perm_codename):
                return view_func(request, *args, **kwargs)
            messages.error(request, "You do not have permission to perform this action.")
            raise PermissionDenied(f"Missing permission: {perm_codename}")

        return _wrapped

    return _decorator


def resolve_post_login_url(user):
    if is_admin_user(user):
        return "/admin-dashboard/"
    return "/cashier/pos/"