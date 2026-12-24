from django.urls import path

from .views import (
    cancel_order,
    merchant_order_items,
    order_detail,
    order_list_create,
    update_order_item_status,
)

urlpatterns = [
    path("", order_list_create, name="order_list_create"),
    path(
        "merchant/items/",
        merchant_order_items,
        name="merchant_order_items",
    ),
    path(
        "items/<int:order_item_id>/status/",
        update_order_item_status,
        name="update_order_item_status",
    ),
    path(
        "<int:order_id>/cancel/",
        cancel_order,
        name="cancel_order",
    ),
    path("<int:order_id>/", order_detail, name="order_detail"),
]
