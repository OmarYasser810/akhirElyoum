from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import redirect, render
from .forms import ProfileUpdateForm


def register_view(request):
    if request.user.is_authenticated:
        return redirect("accounts_profile")

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        phone = request.POST.get("phone", "").strip()
        full_name = request.POST.get("full_name", "").strip()
        role = request.POST.get("role", "")
        password = request.POST.get("password", "")
        password_confirm = request.POST.get("password_confirm", "")

        if role not in (
            get_user_model().Role.BUYER,
            get_user_model().Role.MERCHANT,
        ):
            return render(request, "accounts/auth.html", {
                "mode": "register",
                "error": "Choose either Buyer or Merchant.",
                "selected_role": role,
            })

        if password != password_confirm:
            return render(request, "accounts/auth.html", {
                "mode": "register",
                "error": "Passwords do not match.",
                "selected_role": role,
            })

        try:
            validate_password(password)
        except ValidationError as exc:
            return render(request, "accounts/auth.html", {
                "mode": "register",
                "error": " ".join(exc.messages),
                "selected_role": role,
            })

        try:
            user = get_user_model().objects.create_user(
                email=email,
                phone=phone,
                password=password,
                full_name=full_name,
                role=role,
            )
        except ValueError as exc:
            return render(request, "accounts/auth.html", {
                "mode": "register",
                "error": str(exc),
                "selected_role": role,
            })
        except IntegrityError:
            return render(request, "accounts/auth.html", {
                "mode": "register",
                "error": "An account with this email or phone already exists.",
                "selected_role": role,
            })

        login(request, user)
        return redirect("accounts_profile")

    return render(request, "accounts/auth.html", {
        "mode": "register",
        "selected_role": get_user_model().Role.BUYER,
    })


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts_profile")

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        user = authenticate(request, email=email, password=password)

        if user is not None:
            login(request, user)
            return redirect("accounts_profile")

        return render(request, "accounts/auth.html", {
            "mode": "login",
            "error": "Invalid email or password.",
        })

    return render(request, "accounts/auth.html", {"mode": "login"})


@login_required
def logout_view(request):
    logout(request)
    return redirect("accounts_login")


@login_required
def accounts_profile(request):
    return render(request, "accounts/profile.html", {"user": request.user})


@login_required
def account_update(request):
    form = ProfileUpdateForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("accounts_profile")
    return render(request, "accounts/update.html", {"form": form})


@login_required
def account_delete(request):
    error = ""
    if request.method == "POST":
        password = request.POST.get("password", "")
        if request.user.check_password(password):
            request.user.is_active = False
            request.user.save(update_fields=["is_active"])
            logout(request)
            return redirect("home")
        error = "Password is incorrect."

    return render(
        request,
        "accounts/delete.html",
        {"error": error},
    )


def home_view(request):
    return render(request, "accounts/home.html")