from django.urls import path

from .views import (
    merchant_dashboard,
    merchant_profile_setup,
    product_create,
    product_delete,
    product_update,
)


urlpatterns = [
    path("", merchant_dashboard, name="merchant_dashboard"),
    path("setup/", merchant_profile_setup, name="merchant_profile_setup"),
    path("products/add/", product_create, name="product_create"),
    path("products/<int:item_id>/edit/", product_update, name="product_update"),
    path("products/<int:item_id>/delete/", product_delete, name="product_delete"),
]