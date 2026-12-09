from django.contrib.auth import authenticate, get_user_model, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.core.validators import validate_email
from django.shortcuts import redirect, render
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from .forms import ProfileUpdateForm


@api_view(["POST"])
@permission_classes([AllowAny])
def register_view(request):
    email = request.data.get("email")
    phone = request.data.get("phone")
    full_name = request.data.get("full_name", "")
    role = request.data.get("role")
    password = request.data.get("password")
    password_confirm = request.data.get("password_confirm")

    if not isinstance(email, str) or not email.strip():
        return Response(
            {"detail": "Email is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        validate_email(email.strip())
    except ValidationError:
        return Response(
            {"detail": "Enter a valid email address."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not isinstance(phone, str) or not phone.strip():
        return Response(
            {"detail": "Phone is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not isinstance(full_name, str):
        return Response(
            {"detail": "Full name must be a string."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if role not in (
        get_user_model().Role.BUYER,
        get_user_model().Role.MERCHANT,
    ):
        return Response(
            {"detail": "Choose either Buyer or Merchant."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not isinstance(password, str) or not password:
        return Response(
            {"detail": "Password is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not isinstance(password_confirm, str) or password != password_confirm:
        return Response(
            {"detail": "Passwords do not match."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        validate_password(password)
    except ValidationError as exc:
        return Response(
            {"detail": " ".join(exc.messages)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        with transaction.atomic():
            user = get_user_model().objects.create_user(
                email=email.strip().lower(),
                phone=phone.strip(),
                password=password,
                full_name=full_name.strip(),
                role=role,
            )
    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except IntegrityError:
        return Response(
            {"detail": "An account with this email or phone already exists."},
            status=status.HTTP_409_CONFLICT,
        )

    return _token_response(user, status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    email = request.data.get("email")
    password = request.data.get("password")

    if not isinstance(email, str) or not email.strip():
        return Response(
            {"detail": "Email is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not isinstance(password, str) or not password:
        return Response(
            {"detail": "Password is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(
        request,
        email=email.strip().lower(),
        password=password,
    )
    if user is None:
        return Response(
            {"detail": "Invalid email or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    return _token_response(user)


def _token_response(user, response_status=status.HTTP_200_OK):
    refresh = RefreshToken.for_user(user)
    return Response({
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "user": {
            "id": user.user_id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
    }, status=response_status)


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