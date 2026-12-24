from django.contrib import admin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from .models import Merchant, User


class AccountCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email", "phone", "full_name", "role")
        field_classes = {}


class AccountChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"
        field_classes = {}


@admin.register(User)
class AccountUserAdmin(admin.ModelAdmin):
    form = AccountChangeForm
    add_form = AccountCreationForm
    list_display = (
        "email",
        "full_name",
        "phone",
        "role",
        "is_active",
        "is_staff",
    )
    list_filter = ("role", "is_active", "is_staff", "is_superuser")
    search_fields = ("email", "full_name", "phone")
    ordering = ("email",)
    filter_horizontal = ("groups", "user_permissions")
    readonly_fields = (
        "user_id",
        "is_active",
        "last_login",
        "date_joined",
        "created_at",
        "updated_at",
        "deactivation_reason",
        "deactivated_at",
        "deactivated_by",
    )
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("full_name", "phone", "role")}),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Dates",
            {
                "fields": (
                    "last_login",
                    "date_joined",
                    "created_at",
                    "updated_at",
                )
            },
        ),
        (
            "Deactivation audit",
            {
                "fields": (
                    "deactivation_reason",
                    "deactivated_at",
                    "deactivated_by",
                )
            },
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "phone",
                    "full_name",
                    "role",
                    "password1",
                    "password2",
                    "is_staff",
                    "is_superuser",
                ),
            },
        ),
    )

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return self.add_fieldsets
        return super().get_fieldsets(request, obj)


@admin.register(Merchant)
class MerchantAdmin(admin.ModelAdmin):
    list_display = (
        "business_name",
        "user",
        "tax_number",
        "status",
        "created_at",
        "reviewed_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "business_name",
        "tax_number",
        "user__email",
        "user__full_name",
    )
    readonly_fields = (
        "status",
        "rejection_reason",
        "reviewed_at",
        "created_at",
        "updated_at",
    )
