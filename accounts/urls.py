from django.urls import path
from .views import (
    accounts_profile,
    account_delete,
    account_update,
    login_view,
    logout_view,
    register_view,
)

urlpatterns = [
    path("", accounts_profile, name="accounts_profile"),
    path("login/", login_view, name="accounts_login"),
    path("register/", register_view, name="accounts_register"),
    path("logout/", logout_view, name="accounts_logout"),
    path("update/", account_update, name="account_update"),
    path("delete/", account_delete, name="account_delete"),
]