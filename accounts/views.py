from django.contrib.auth import authenticate, get_user_model, logout
from django.db import IntegrityError, transaction
from django.shortcuts import redirect
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
    throttle_scope,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from .models import Merchant
from .serializers import (
    AdminAccountDeactivationSerializer,
    AdminMerchantDetailsSerializer,
    AdminUserSerializer,
    AdminUserUpdateSerializer,
    AccountDeactivationSerializer,
    CustomerProfileResponseSerializer,
    CustomerProfileUpdateSerializer,
    LoginSerializer,
    MerchantDetailsSerializer,
    MerchantProfileResponseSerializer,
    MerchantProfileUpdateSerializer,
    MerchantRejectionSerializer,
    RefreshTokenSerializer,
    RegisterSerializer,
    TokenResponseSerializer,
)


def _is_admin(user):
    return user.is_staff or user.is_superuser


def _customer_profile_response(user):
    return Response(CustomerProfileResponseSerializer({"user": user}).data)


def _validation_error_response(serializer, *, detail_only=False):
    errors = serializer.errors
    if detail_only:
        first_error = next(iter(errors.values()))
        if isinstance(first_error, (list, tuple)):
            first_error = first_error[0]
        return Response(
            {"detail": str(first_error)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if "detail" in errors:
        detail = errors["detail"]
        if isinstance(detail, (list, tuple)):
            detail = detail[0]
        return Response(
            {"detail": str(detail)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(errors, status=status.HTTP_400_BAD_REQUEST)


def _token_response(user, response_status=status.HTTP_200_OK):
    refresh = RefreshToken.for_user(user)
    data = {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "user": user,
    }
    return Response(
        TokenResponseSerializer(data).data,
        status=response_status,
    )


@api_view(["POST"])
@throttle_classes([ScopedRateThrottle])
@throttle_scope("account_register")
@permission_classes([AllowAny])
def register_view(request):
    serializer = RegisterSerializer(data=request.data)
    if not serializer.is_valid():
        return _validation_error_response(serializer, detail_only=True)
    data = serializer.validated_data

    creating_merchant_profile = False
    try:
        with transaction.atomic():
            user = get_user_model().objects.create_user(
                email=data["email"],
                phone=data["phone"],
                password=data["password"],
                full_name=data["full_name"],
                role=data["role"],
            )
            if data["role"] == get_user_model().Role.MERCHANT:
                creating_merchant_profile = True
                Merchant.objects.create(
                    user=user,
                    business_name=data["business_name"],
                    tax_number=data["tax_number"],
                )
    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except IntegrityError:
        if creating_merchant_profile:
            return Response(
                {"detail": "A merchant with this tax number already exists."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            {"detail": "An account with this email or phone already exists."},
            status=status.HTTP_409_CONFLICT,
        )

    return _token_response(user, status.HTTP_201_CREATED)


@api_view(["POST"])
@throttle_classes([ScopedRateThrottle])
@throttle_scope("account_login")
@permission_classes([AllowAny])
def login_view(request):
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return _validation_error_response(serializer, detail_only=True)
    data = serializer.validated_data

    user = authenticate(
        request,
        email=data["email"],
        password=data["password"],
    )
    if user is None:
        return Response(
            {"detail": "Invalid email or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    return _token_response(user)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def customer_profile_view(request):
    user = request.user
    if user.role != get_user_model().Role.CUSTOMER:
        return Response(
            {"detail": "Customer access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if request.method == "PATCH":
        return _update_customer_profile(user, request.data)

    return _customer_profile_response(user)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def merchant_profile_view(request):
    user = request.user
    if user.role != get_user_model().Role.MERCHANT:
        return Response(
            {"detail": "Merchant access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        merchant = user.merchant_profile
    except Merchant.DoesNotExist:
        return Response(
            {"detail": "Merchant profile not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "PATCH":
        return _update_merchant_profile(user, merchant, request.data)

    return Response(
        MerchantProfileResponseSerializer({
            "user": user,
            "merchant": merchant,
        }).data
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def approve_merchant(request, merchant_id):
    if not _is_admin(request.user):
        return Response(
            {"detail": "Admin access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        merchant = Merchant.objects.get(pk=merchant_id)
    except Merchant.DoesNotExist:
        return Response(
            {"detail": "Merchant not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if merchant.status != Merchant.Status.APPROVED:
        merchant.status = Merchant.Status.APPROVED
        merchant.rejection_reason = ""
        merchant.reviewed_at = timezone.now()
        merchant.save(
            update_fields=("status", "rejection_reason", "reviewed_at")
        )

    return Response(MerchantDetailsSerializer(merchant).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reject_merchant(request, merchant_id):
    if not _is_admin(request.user):
        return Response(
            {"detail": "Admin access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = MerchantRejectionSerializer(data=request.data)
    if not serializer.is_valid():
        return _validation_error_response(serializer, detail_only=True)

    try:
        merchant = Merchant.objects.get(pk=merchant_id)
    except Merchant.DoesNotExist:
        return Response(
            {"detail": "Merchant not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    if merchant.status != Merchant.Status.PENDING:
        return Response(
            {"detail": "Only pending merchant applications can be rejected."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    merchant.status = Merchant.Status.REJECTED
    merchant.rejection_reason = serializer.validated_data["reason"]
    merchant.reviewed_at = timezone.now()
    merchant.save(
        update_fields=("status", "rejection_reason", "reviewed_at")
    )
    return Response(MerchantDetailsSerializer(merchant).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def pending_merchants(request):
    if not _is_admin(request.user):
        return Response(
            {"detail": "Admin access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    merchants = Merchant.objects.filter(
        status=Merchant.Status.PENDING,
    ).select_related("user").order_by("created_at")
    return Response(AdminMerchantDetailsSerializer(merchants, many=True).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_users(request):
    if not _is_admin(request.user):
        return Response(
            {"detail": "Admin access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    role = request.query_params.get("role")
    valid_roles = {
        role_value for role_value, _ in get_user_model().Role.choices
    }
    if role and role not in valid_roles:
        return Response(
            {"detail": "Role must be either customer or merchant."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    users = get_user_model().objects.select_related(
        "merchant_profile"
    ).order_by("user_id")
    if role:
        users = users.filter(role=role)
    return Response(AdminUserSerializer(users, many=True).data)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def admin_update_user(request, user_id):
    if not _is_admin(request.user):
        return Response(
            {"detail": "Admin access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        user = get_user_model().objects.select_related(
            "merchant_profile"
        ).get(user_id=user_id)
    except get_user_model().DoesNotExist:
        return Response(
            {"detail": "User not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    serializer = AdminUserUpdateSerializer(
        user,
        data=request.data,
        partial=True,
    )
    if not serializer.is_valid():
        return _validation_error_response(serializer)
    try:
        with transaction.atomic():
            serializer.save()
    except IntegrityError:
        return Response(
            {
                "detail": (
                    "An account or merchant profile with these values "
                    "already exists."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )
    user.refresh_from_db()
    return Response(AdminUserSerializer(user).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def admin_deactivate_user(request, user_id):
    if not _is_admin(request.user):
        return Response(
            {"detail": "Admin access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = AdminAccountDeactivationSerializer(data=request.data)
    if not serializer.is_valid():
        return _validation_error_response(serializer, detail_only=True)

    try:
        user = get_user_model().objects.get(user_id=user_id)
    except get_user_model().DoesNotExist:
        return Response(
            {"detail": "User not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if user.user_id == request.user.user_id:
        return Response(
            {"detail": "You cannot deactivate your own account through this endpoint."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if (user.is_staff or user.is_superuser) and not request.user.is_superuser:
        return Response(
            {"detail": "Only a superuser can deactivate a staff account."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if user.is_active:
        user.is_active = False
        user.deactivation_reason = serializer.validated_data["reason"]
        user.deactivated_at = timezone.now()
        user.deactivated_by = request.user
        user.save(
            update_fields=(
                "is_active",
                "deactivation_reason",
                "deactivated_at",
                "deactivated_by",
            )
        )
    return Response(status=status.HTTP_204_NO_CONTENT)


def _update_merchant_profile(user, merchant, data):
    if merchant.status == Merchant.Status.APPROVED:
        return Response(
            {"detail": "Approved merchant profiles cannot be changed here."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    serializer = MerchantProfileUpdateSerializer(
        merchant,
        data=data,
        partial=True,
    )
    if not serializer.is_valid():
        return _validation_error_response(serializer)
    try:
        with transaction.atomic():
            merchant = serializer.save()
            if merchant.status == Merchant.Status.REJECTED:
                merchant.status = Merchant.Status.PENDING
                merchant.rejection_reason = ""
                merchant.reviewed_at = None
                merchant.save(
                    update_fields=(
                        "status",
                        "rejection_reason",
                        "reviewed_at",
                        "updated_at",
                    )
                )
    except IntegrityError:
        return Response(
            {"detail": "A merchant with this tax number already exists."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        MerchantProfileResponseSerializer({
            "user": user,
            "merchant": merchant,
        }).data
    )


def _update_customer_profile(user, data):
    serializer = CustomerProfileUpdateSerializer(
        user,
        data=data,
        partial=True,
    )
    if not serializer.is_valid():
        return _validation_error_response(serializer)
    try:
        with transaction.atomic():
            serializer.save()
    except IntegrityError:
        return Response(
            {"detail": "An account with this email or phone already exists."},
            status=status.HTTP_409_CONFLICT,
        )

    return _customer_profile_response(user)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def account_update(request):
    user = request.user
    if user.role != get_user_model().Role.CUSTOMER:
        return Response(
            {"detail": "Customer access required."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return _update_customer_profile(user, request.data)


@api_view(["POST"])
@authentication_classes([JWTAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def logout_view(request):
    if isinstance(request.successful_authenticator, SessionAuthentication):
        logout(request)
        return redirect("accounts_login")

    user = request.user
    serializer = RefreshTokenSerializer(data=request.data)
    if not serializer.is_valid():
        return _validation_error_response(serializer, detail_only=True)
    try:
        refresh = RefreshToken(serializer.validated_data["refresh"])
    except TokenError:
        return Response(
            {"detail": "Refresh token is invalid or expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if str(refresh.get("user_id")) != str(user.user_id):
        return Response(
            {"detail": "Refresh token does not belong to the authenticated user."},
            status=status.HTTP_403_FORBIDDEN,
        )

    refresh.blacklist()
    return Response({"detail": "Logged out successfully."})


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def account_deactivate(request):
    user = request.user

    serializer = AccountDeactivationSerializer(data=request.data)
    if not serializer.is_valid():
        return _validation_error_response(serializer, detail_only=True)
    if not user.check_password(serializer.validated_data["password"]):
        return Response(
            {"detail": "Password is incorrect."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user.is_active = False
    user.deactivation_reason = "User-initiated account deactivation."
    user.deactivated_at = timezone.now()
    user.deactivated_by = user
    user.save(
        update_fields=(
            "is_active",
            "deactivation_reason",
            "deactivated_at",
            "deactivated_by",
        )
    )
    return Response(status=status.HTTP_204_NO_CONTENT)
