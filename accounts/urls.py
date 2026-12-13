from django.urls import path
from .views import (
    account_deactivate,
    account_update,
    approve_merchant,
    customer_profile_view,
    login_view,
    logout_view,
    merchant_profile_view,
    pending_merchants,
    register_view,
)

urlpatterns = [
    path(
        "admin/merchants/<int:merchant_id>/approve/",
        approve_merchant,
        name="approve_merchant",
    ),
    path(
        "admin/merchants/pending/",
        pending_merchants,
        name="pending_merchants",
    ),
    path("customer/profile/", customer_profile_view, name="customer_profile"),
    path("customer/update/", account_update, name="account_update"),
    path("merchant/profile/", merchant_profile_view, name="merchant_profile"),
    path("deactivate/", account_deactivate, name="account_deactivate"),
    path("login/", login_view, name="accounts_login"),
    path("register/", register_view, name="accounts_register"),
    path("logout/", logout_view, name="accounts_logout"),
]