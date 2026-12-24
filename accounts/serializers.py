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
    business_name = serializers.CharField(required=False, max_length=150)
    tax_number = serializers.CharField(required=False, max_length=32)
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
        merchant_fields = {"business_name", "tax_number"}
        supplied_merchant_fields = merchant_fields.intersection(attrs)
        if attrs["role"] == get_user_model().Role.MERCHANT:
            missing_fields = [
                field
                for field in ("business_name", "tax_number")
                if field not in attrs
            ]
            if missing_fields:
                errors = {
                    field: "This field is required for merchant registration."
                    for field in missing_fields
                }
                raise serializers.ValidationError(errors)
        elif supplied_merchant_fields:
            raise serializers.ValidationError(
                {"detail": "Merchant profile fields require a merchant account."}
            )

        if "tax_number" in attrs and Merchant.objects.filter(
            tax_number=attrs["tax_number"]
        ).exists():
            raise serializers.ValidationError(
                {"tax_number": "A merchant with this tax number already exists."}
            )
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
        if "business_name" in attrs:
            attrs["business_name"] = attrs["business_name"].strip()
        if "tax_number" in attrs:
            attrs["tax_number"] = attrs["tax_number"].strip()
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


class AdminMerchantDetailsSerializer(MerchantDetailsSerializer):
    user = ProfileUserSerializer(read_only=True)

    class Meta(MerchantDetailsSerializer.Meta):
        fields = MerchantDetailsSerializer.Meta.fields + ("user",)


class AdminUserSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="user_id", read_only=True)
    merchant = AdminMerchantDetailsSerializer(
        source="merchant_profile",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = get_user_model()
        fields = (
            "id",
            "email",
            "full_name",
            "phone",
            "role",
            "is_active",
            "deactivation_reason",
            "deactivated_at",
            "deactivated_by",
            "created_at",
            "updated_at",
            "merchant",
        )


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    business_name = serializers.CharField(required=False, max_length=150)
    tax_number = serializers.CharField(required=False, max_length=32)

    class Meta:
        model = get_user_model()
        fields = (
            "email",
            "full_name",
            "phone",
            "business_name",
            "tax_number",
        )

    def validate_email(self, value):
        return value.lower()

    def validate_tax_number(self, value):
        merchants = Merchant.objects.filter(tax_number=value)
        if self.instance.role == get_user_model().Role.MERCHANT:
            try:
                merchant = self.instance.merchant_profile
            except Merchant.DoesNotExist:
                merchant = None
            if merchant is not None:
                merchants = merchants.exclude(pk=merchant.pk)
        if merchants.exists():
            raise serializers.ValidationError(
                "A merchant with this tax number already exists."
            )
        return value

    def validate(self, attrs):
        if not isinstance(self.initial_data, dict):
            raise serializers.ValidationError(
                {"detail": "Account data must be a JSON object."}
            )
        if not self.initial_data:
            raise serializers.ValidationError(
                {"detail": "Provide at least one account field to update."}
            )
        if set(self.initial_data) - set(self.fields):
            raise serializers.ValidationError(
                {"detail": "Only account and merchant profile fields can be updated."}
            )

        merchant_fields = {"business_name", "tax_number"}
        if merchant_fields.intersection(attrs):
            if self.instance.role != get_user_model().Role.MERCHANT:
                raise serializers.ValidationError(
                    {"detail": "Merchant profile fields require a merchant account."}
                )
            try:
                self.instance.merchant_profile
            except Merchant.DoesNotExist as exc:
                raise serializers.ValidationError(
                    {"detail": "Merchant profile not found."}
                ) from exc
        return attrs

    def update(self, instance, validated_data):
        merchant_fields = {
            field: validated_data.pop(field)
            for field in ("business_name", "tax_number")
            if field in validated_data
        }

        for field, value in validated_data.items():
            setattr(instance, field, value)
        if validated_data:
            instance.save()

        if merchant_fields:
            merchant = instance.merchant_profile
            for field, value in merchant_fields.items():
                setattr(merchant, field, value)
            merchant.save(update_fields=(*merchant_fields, "updated_at"))
        return instance


class MerchantProfileResponseSerializer(serializers.Serializer):
    user = ProfileUserSerializer()
    merchant = MerchantDetailsSerializer()


class MerchantProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Merchant
        fields = ("business_name", "tax_number")
        extra_kwargs = {
            "business_name": {"required": False},
            "tax_number": {"required": False},
        }

    def validate(self, attrs):
        if not isinstance(self.initial_data, dict):
            raise serializers.ValidationError(
                {"detail": "Merchant profile data must be a JSON object."}
            )
        if not self.initial_data:
            raise serializers.ValidationError(
                {"detail": "Provide at least one merchant field to update."}
            )
        if set(self.initial_data) - set(self.fields):
            raise serializers.ValidationError(
                {"detail": "Only business_name and tax_number can be updated."}
            )
        return attrs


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


class AdminAccountDeactivationSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)


class MerchantRejectionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)
