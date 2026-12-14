from django.urls import path

from .views import calculate_ai_price, create_product, manage_product

urlpatterns = [
    path("", create_product, name="create_product"),
    path("<int:item_id>/", manage_product, name="manage_product"),
    path("pricing/calculate/", calculate_ai_price, name="calculate_ai_price"),
]