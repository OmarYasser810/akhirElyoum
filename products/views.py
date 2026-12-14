from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Merchant, User
from .ai_service import (
    AIServiceResponseError,
    AIServiceUnavailable,
    InvalidProductLifetimeError,
    ProductExpiredError,
    calculate_item_price,
)
from .models import Item
from .serializers import PricingCalculationSerializer, ProductSerializer


def _approved_merchant(request):
    if request.user.role != User.Role.MERCHANT:
        return None, Response(
            {"detail": "Merchant access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        merchant = request.user.merchant_profile
    except Merchant.DoesNotExist:
        return None, Response(
            {"detail": "Merchant profile not found."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if merchant.status != Merchant.Status.APPROVED:
        return None, Response(
            {"detail": "Merchant approval is required to manage products."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return merchant, None


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_product(request):
    merchant, error_response = _approved_merchant(request)
    if error_response is not None:
        return error_response

    serializer = ProductSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    product = serializer.save(merchant=merchant)
    return Response(
        ProductSerializer(product).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["PUT", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def manage_product(request, item_id):
    merchant, error_response = _approved_merchant(request)
    if error_response is not None:
        return error_response

    try:
        product = Item.objects.get(item_id=item_id, merchant=merchant)
    except Item.DoesNotExist:
        return Response(
            {"detail": "Product not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "DELETE":
        product.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ProductSerializer(
        product,
        data=request.data,
        partial=request.method == "PATCH",
    )
    serializer.is_valid(raise_exception=True)
    product = serializer.save()
    return Response(ProductSerializer(product).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def merchant_inventory(request):
    if request.user.role != User.Role.MERCHANT:
        return Response(
            {"detail": "Merchant access required."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        merchant = request.user.merchant_profile
    except Merchant.DoesNotExist:
        return Response(
            {"detail": "Merchant profile not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    products = Item.objects.filter(merchant=merchant).select_related("category")
    return Response(ProductSerializer(products, many=True).data)


@api_view(["POST"])
def calculate_ai_price(request):
    serializer = PricingCalculationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    pricing_options = serializer.validated_data

    try:
        product = Item.objects.get(item_id=pricing_options["product_id"])
    except Item.DoesNotExist:
        return Response(
            {"detail": "Product not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    try:
        result = calculate_item_price(product, pricing_options)
    except ProductExpiredError:
        return Response(
            {"detail": "Product has expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except InvalidProductLifetimeError:
        return Response(
            {"detail": "Product expiration must be after its listing time."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    except AIServiceUnavailable:
        return Response(
            {"detail": "The AI pricing service is unavailable."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except AIServiceResponseError:
        return Response(
            {"detail": "The AI pricing service returned an invalid response."},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    minimum_price = product.base_price * (1 - pricing_options["max_discount"])
    maximum_price = product.base_price * (1 - pricing_options["min_discount"])
    minimum_percentage = pricing_options["min_discount"] * 100
    maximum_percentage = pricing_options["max_discount"] * 100
    if (
        not minimum_price <= result["current_price"] <= maximum_price
        or not minimum_percentage
        <= result["discount_percentage"]
        <= maximum_percentage
    ):
        return Response(
            {"detail": "The calculated price is outside the allowed discount limits."},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    return Response(result)
