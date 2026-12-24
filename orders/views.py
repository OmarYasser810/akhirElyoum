from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Merchant, User
from products.models import Item
from .models import Order, OrderItem
from .serializers import (
    MerchantOrderItemSerializer,
    OrderCreateSerializer,
    OrderItemStatusSerializer,
    OrderSerializer,
)


def _merchant_for_request(request):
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
            status=status.HTTP_404_NOT_FOUND,
        )
    return merchant, None


def _customer_for_request(request):
    if request.user.role != User.Role.CUSTOMER:
        return Response(
            {"detail": "Customer access required."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def _order_with_items(order_id, customer):
    return Order.objects.prefetch_related("items").get(
        order_id=order_id,
        customer=customer,
    )


def _recalculate_order_total(order):
    total = order.items.exclude(
        status=OrderItem.Status.CANCELLED,
    ).aggregate(total=Sum("line_total"))["total"]
    order.total_amount = total if total is not None else Decimal("0.00")
    order.save(update_fields=("total_amount", "updated_at"))


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def order_list_create(request):
    customer_error = _customer_for_request(request)
    if customer_error is not None:
        return customer_error

    if request.method == "GET":
        orders = Order.objects.filter(customer=request.user).prefetch_related("items")
        return Response(OrderSerializer(orders, many=True).data)

    serializer = OrderCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    requested_items = serializer.validated_data["items"]
    product_ids = [item["product_id"] for item in requested_items]

    with transaction.atomic():
        products = list(
            Item.objects.select_for_update()
            .select_related("merchant")
            .filter(item_id__in=product_ids)
            .order_by("item_id")
        )
        now = timezone.now()
        products_by_id = {product.item_id: product for product in products}
        missing_ids = set(product_ids) - products_by_id.keys()
        if missing_ids:
            return Response(
                {"detail": "One or more products were not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        line_data = []
        total_amount = Decimal("0.00")
        for requested in requested_items:
            product = products_by_id[requested["product_id"]]
            if product.expires_at <= now:
                return Response(
                    {"detail": f"Product {product.item_id} has expired."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if product.merchant.status != Merchant.Status.APPROVED:
                return Response(
                    {"detail": f"Product {product.item_id} is not available."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if product.qty_available < requested["quantity"]:
                return Response(
                    {"detail": f"Insufficient stock for product {product.item_id}."},
                    status=status.HTTP_409_CONFLICT,
                )

            line_total = product.current_price * requested["quantity"]
            total_amount += line_total
            line_data.append((product, requested["quantity"], line_total))

        order = Order.objects.create(
            customer=request.user,
            total_amount=total_amount,
        )
        order_items = []
        for product, quantity, line_total in line_data:
            product.qty_available -= quantity
            product.save(update_fields=("qty_available",))
            order_items.append(
                OrderItem(
                    order=order,
                    product=product,
                    product_title=product.title,
                    quantity=quantity,
                    unit_price=product.current_price,
                    line_total=line_total,
                )
            )
        OrderItem.objects.bulk_create(order_items)

    order = _order_with_items(order.order_id, request.user)
    return Response(
        OrderSerializer(order).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def order_detail(request, order_id):
    customer_error = _customer_for_request(request)
    if customer_error is not None:
        return customer_error

    try:
        order = _order_with_items(order_id, request.user)
    except Order.DoesNotExist:
        return Response(
            {"detail": "Order not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    return Response(OrderSerializer(order).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def cancel_order(request, order_id):
    customer_error = _customer_for_request(request)
    if customer_error is not None:
        return customer_error

    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(
                order_id=order_id,
                customer=request.user,
            )
        except Order.DoesNotExist:
            return Response(
                {"detail": "Order not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        order_items = list(
            OrderItem.objects.select_for_update()
            .filter(order=order)
            .order_by("order_item_id")
        )
        if any(
            item.status in (
                OrderItem.Status.CONFIRMED,
                OrderItem.Status.COMPLETED,
            )
            for item in order_items
        ):
            return Response(
                {"detail": "Only pending orders can be cancelled by the customer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pending_items = [
            item for item in order_items if item.status == OrderItem.Status.PENDING
        ]
        if not pending_items:
            return Response(
                {"detail": "The order has no pending items to cancel."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        product_ids = {item.product_id for item in pending_items}
        products = {
            product.item_id: product
            for product in Item.objects.select_for_update()
            .filter(item_id__in=product_ids)
            .order_by("item_id")
        }
        now = timezone.now()
        for item in pending_items:
            product = products[item.product_id]
            if item.restocked_at is None:
                product.qty_available += item.quantity
                product.save(update_fields=("qty_available",))
                item.restocked_at = now
            item.status = OrderItem.Status.CANCELLED
            item.save(update_fields=("status", "restocked_at"))

        _recalculate_order_total(order)
        order.refresh_status()

    return Response(OrderSerializer(_order_with_items(order_id, request.user)).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def merchant_order_items(request):
    merchant, error_response = _merchant_for_request(request)
    if error_response is not None:
        return error_response

    items = (
        OrderItem.objects.filter(product__merchant=merchant)
        .select_related("order", "product")
        .order_by("-order__created_at", "order_item_id")
    )
    return Response(MerchantOrderItemSerializer(items, many=True).data)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_order_item_status(request, order_item_id):
    merchant, error_response = _merchant_for_request(request)
    if error_response is not None:
        return error_response
    if merchant.status != Merchant.Status.APPROVED:
        return Response(
            {"detail": "Merchant approval is required to manage orders."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = OrderItemStatusSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    target_status = serializer.validated_data["status"]

    order_id = (
        OrderItem.objects.filter(
            order_item_id=order_item_id,
            product__merchant=merchant,
        )
        .values_list("order_id", flat=True)
        .first()
    )
    if order_id is None:
        return Response(
            {"detail": "Order item not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    with transaction.atomic():
        order = Order.objects.select_for_update().get(order_id=order_id)
        try:
            order_item = (
                OrderItem.objects.select_for_update()
                .select_related("product")
                .get(
                    order_item_id=order_item_id,
                    order=order,
                    product__merchant=merchant,
                )
            )
        except OrderItem.DoesNotExist:
            return Response(
                {"detail": "Order item not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        allowed_transitions = {
            OrderItem.Status.PENDING: {
                OrderItem.Status.CONFIRMED,
                OrderItem.Status.CANCELLED,
            },
            OrderItem.Status.CONFIRMED: {
                OrderItem.Status.COMPLETED,
                OrderItem.Status.CANCELLED,
            },
        }
        if target_status not in allowed_transitions.get(order_item.status, set()):
            return Response(
                {"detail": "This order item status transition is not allowed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if target_status == OrderItem.Status.CANCELLED:
            product = Item.objects.select_for_update().get(
                item_id=order_item.product_id,
            )
            if order_item.restocked_at is None:
                product.qty_available += order_item.quantity
                product.save(update_fields=("qty_available",))
                order_item.restocked_at = timezone.now()

        order_item.status = target_status
        update_fields = ["status"]
        if order_item.restocked_at is not None:
            update_fields.append("restocked_at")
        order_item.save(update_fields=update_fields)
        _recalculate_order_total(order)
        order.refresh_status()

    order_item = OrderItem.objects.select_related("order", "product").get(
        order_item_id=order_item_id,
    )
    return Response(MerchantOrderItemSerializer(order_item).data)
