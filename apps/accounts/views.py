from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import get_user_role, resolve_post_login_url


def login_view(request):
    if request.user.is_authenticated:
        return redirect(resolve_post_login_url(request.user))

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}.")
            next_url = request.POST.get("next") or request.GET.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect(resolve_post_login_url(user))
        messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm(request)

    form.fields["username"].widget.attrs.update(
        {"class": "form-control", "placeholder": "Enter username"}
    )
    form.fields["password"].widget.attrs.update(
        {"class": "form-control", "placeholder": "Enter password"}
    )

    return render(
        request,
        "accounts/login.html",
        {
            "page_title": "Sign In",
            "form": form,
            "next": request.GET.get("next", ""),
        },
    )


@require_POST
@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("accounts:login")


@login_required
def profile_view(request):
    password_form = PasswordChangeForm(request.user)
    for field_name in ("old_password", "new_password1", "new_password2"):
        password_form.fields[field_name].widget.attrs.update({"class": "form-control"})

    if request.method == "POST":
        password_form = PasswordChangeForm(request.user, request.POST)
        for field_name in ("old_password", "new_password1", "new_password2"):
            password_form.fields[field_name].widget.attrs.update({"class": "form-control"})

        if password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been updated.")
            return redirect("accounts:profile")
        messages.error(request, "Please correct the password errors below.")

    role = get_user_role(request.user)
    profile = getattr(request.user, "profile", None)

    return render(
        request,
        "accounts/profile.html",
        {
            "page_title": "My Profile",
            "active_nav": "profile",
            "role_label": profile.get_role_display() if profile else str(role),
            "profile": profile,
            "password_form": password_form,
            "breadcrumbs": [
                {"label": "Home", "url": "/"},
                {"label": "My Profile", "url": ""},
            ],
        },
    )


def permission_denied_view(request, exception=None):
    return render(
        request,
        "errors/403.html",
        {
            "page_title": "Access Denied",
            "reason": str(exception) if exception else "You do not have permission to access this resource.",
        },
        status=403,
    )