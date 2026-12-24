from django.urls import path

from .views import (
    calculate_ai_price,
    manage_product,
    merchant_inventory,
    product_list,
)

urlpatterns = [
    path("", product_list, name="product_list"),
    path(
        "merchant/inventory/",
        merchant_inventory,
        name="merchant_inventory",
    ),
    path(
        "pricing/calculate/",
        calculate_ai_price,
        name="calculate_ai_price",
    ),
    path("<int:item_id>/", manage_product, name="manage_product"),
]