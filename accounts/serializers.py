from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from rest_framework import serializers
from .models import Merchant


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(
        error_messages={
            "required": "Email is required.",
            "blank": "Email is required.",
            "invalid": "Enter a valid email address.",
        },
    )
    phone = serializers.CharField(
        error_messages={
            "required": "Phone is required.",
            "blank": "Phone is required.",
        },
    )
    full_name = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=120,
        error_messages={
            "required": "Full name is required.",
            "blank": "Full name is required.",
            "invalid": "Full name must be a string.",
        },
    )
    role = serializers.ChoiceField(
        choices=(
            (get_user_model().Role.CUSTOMER, "Customer"),
            (get_user_model().Role.MERCHANT, "Merchant"),
        ),
        error_messages={"invalid_choice": "Choose either Customer or Merchant."},
    )
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        error_messages={
            "required": "Password is required.",
            "blank": "Password is required.",
        },
    )
    password_confirm = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        error_messages={
            "required": "Passwords do not match.",
            "blank": "Passwords do not match.",
        },
    )

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError(
                {"password_confirm": "Passwords do not match."}
            )
        try:
            validate_password(attrs["password"])
        except ValidationError as exc:
            raise serializers.ValidationError(
                {"password": " ".join(exc.messages)}
            ) from exc

        attrs["email"] = attrs["email"].strip().lower()
        attrs["phone"] = attrs["phone"].strip()
        attrs["full_name"] = attrs["full_name"].strip()
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(
        error_messages={
            "required": "Email is required.",
            "blank": "Email is required.",
            "invalid": "Email is required.",
        },
    )
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        error_messages={
            "required": "Password is required.",
            "blank": "Password is required.",
        },
    )

    def validate_email(self, value):
        return value.strip().lower()


class ProfileUserSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="user_id", read_only=True)

    class Meta:
        model = get_user_model()
        fields = ("id", "email", "full_name", "phone", "role")
        read_only_fields = ("id", "role")


class CustomerProfileResponseSerializer(serializers.Serializer):
    user = ProfileUserSerializer()


class MerchantDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Merchant
        fields = (
            "id",
            "business_name",
            "tax_number",
            "status",
            "rejection_reason",
            "reviewed_at",
            "created_at",
            "updated_at",
        )


class MerchantProfileResponseSerializer(serializers.Serializer):
    user = ProfileUserSerializer()
    merchant = MerchantDetailsSerializer()


class TokenUserSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="user_id", read_only=True)

    class Meta:
        model = get_user_model()
        fields = ("id", "email", "full_name", "role")


class TokenResponseSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    access = serializers.CharField()
    user = TokenUserSerializer()


class CustomerProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = get_user_model()
        fields = ("full_name", "email", "phone")
        extra_kwargs = {
            "full_name": {"required": False},
            "email": {"required": False},
            "phone": {"required": False},
        }

    def validate(self, attrs):
        if not isinstance(self.initial_data, dict):
            raise serializers.ValidationError(
                {"detail": "Profile data must be a JSON object."}
            )
        if not self.initial_data:
            raise serializers.ValidationError(
                {"detail": "Provide at least one profile field to update."}
            )
        if set(self.initial_data) - set(self.fields):
            raise serializers.ValidationError(
                {
                    "detail": (
                        "Only full_name, email, and phone can be updated."
                    )
                }
            )
        if "email" in attrs:
            attrs["email"] = attrs["email"].lower()
        return attrs


class RefreshTokenSerializer(serializers.Serializer):
    refresh = serializers.CharField(
        error_messages={
            "required": "Refresh token is required.",
            "blank": "Refresh token is required.",
        },
    )


class AccountDeactivationSerializer(serializers.Serializer):
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        error_messages={
            "required": "Password is required.",
            "blank": "Password is required.",
        },
    )
