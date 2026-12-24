from decimal import Decimal

from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotAuthenticated
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.models import Merchant, User
from .ai_service import (
    AIServiceResponseError,
    AIServiceUnavailable,
    InvalidProductLifetimeError,
    InvalidProductPriceError,
    ProductExpiredError,
    calculate_item_price,
)
from .models import Item
from .serializers import (
    MerchantProductSerializer,
    PricingCalculationSerializer,
    ProductCatalogQuerySerializer,
    ProductSerializer,
)


def _approved_merchant(request):
    if not request.user.is_authenticated:
        raise NotAuthenticated()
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


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def product_list(request):
    if request.method == "GET":
        query_serializer = ProductCatalogQuerySerializer(
            data=request.query_params,
        )
        query_serializer.is_valid(raise_exception=True)
        filters = query_serializer.validated_data
        products = Item.objects.filter(
            qty_available__gt=0,
            expires_at__gt=timezone.now(),
        ).select_related("category")
        if "category" in filters:
            products = products.filter(category_id=filters["category"])
        if filters.get("search"):
            products = products.filter(title__icontains=filters["search"])
        if "min_price" in filters:
            products = products.filter(
                current_price__gte=filters["min_price"],
            )
        if "max_price" in filters:
            products = products.filter(
                current_price__lte=filters["max_price"],
            )
        products = products.order_by(filters["ordering"])
        return Response(ProductSerializer(products, many=True).data)

    merchant, error_response = _approved_merchant(request)
    if error_response is not None:
        return error_response

    serializer = MerchantProductSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    product = serializer.save(merchant=merchant)
    return Response(
        MerchantProductSerializer(product).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([AllowAny])
def manage_product(request, item_id):
    if request.method == "GET":
        try:
            product = Item.objects.select_related("category").get(
                item_id=item_id,
                qty_available__gt=0,
                expires_at__gt=timezone.now(),
            )
        except Item.DoesNotExist:
            return Response(
                {"detail": "Product not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ProductSerializer(product).data)

    merchant, error_response = _approved_merchant(request)
    if error_response is not None:
        return error_response

    try:
        with transaction.atomic():
            product = Item.objects.select_for_update().get(
                item_id=item_id,
                merchant=merchant,
            )
            if request.method == "DELETE":
                product.delete()
                return Response(status=status.HTTP_204_NO_CONTENT)

            serializer = MerchantProductSerializer(
                product,
                data=request.data,
                partial=request.method == "PATCH",
            )
            serializer.is_valid(raise_exception=True)
            product = serializer.save()
    except Item.DoesNotExist:
        return Response(
            {"detail": "Product not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    except ProtectedError:
        return Response(
            {"detail": "Products in existing orders cannot be deleted."},
            status=status.HTTP_409_CONFLICT,
        )

    return Response(MerchantProductSerializer(product).data)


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
    return Response(MerchantProductSerializer(products, many=True).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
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

    if product.base_price <= 0:
        return Response(
            {"detail": "Product base price must be greater than zero."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    minimum_discount = pricing_options["min_discount"]
    maximum_discount = pricing_options["max_discount"]
    cost_price = product.cost_price or Decimal("0")
    maximum_discount_without_loss = Decimal("1") - (
        cost_price / product.base_price
    )
    pricing_options["max_discount"] = min(
        maximum_discount,
        maximum_discount_without_loss,
    )
    if pricing_options["max_discount"] < minimum_discount:
        return Response(
            {
                "detail": (
                    "The requested discount range would price the product "
                    "below its cost."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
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
    except InvalidProductPriceError:
        return Response(
            {"detail": "Product base price must be greater than zero."},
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

    minimum_price = max(
        product.base_price * (1 - maximum_discount),
        cost_price,
    )
    maximum_price = product.base_price * (1 - minimum_discount)
    minimum_percentage = minimum_discount * 100
    maximum_percentage = maximum_discount * 100
    if (
        not minimum_price <= result["current_price"] <= maximum_price
        or not minimum_percentage
        <= result["discount_percentage"]
        <= maximum_percentage
    ):
        return Response(
            {
                "detail": (
                    "The calculated price is outside the allowed discount limits."
                )
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    return Response(result)