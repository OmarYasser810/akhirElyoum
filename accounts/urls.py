from django.urls import path
from .views import (
    account_update,
    buyer_account_deactivate,
    buyer_profile_view,
    login_view,
    logout_view,
    register_view,
)

urlpatterns = [
    path("profile/", buyer_profile_view, name="buyer_profile"),
    path("update/", account_update, name="account_update"),
    path("deactivate/", buyer_account_deactivate, name="account_deactivate"),
    path("login/", login_view, name="accounts_login"),
    path("register/", register_view, name="accounts_register"),
    path("logout/", logout_view, name="accounts_logout"),
]