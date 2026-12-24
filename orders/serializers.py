from rest_framework import serializers

from .models import Order, OrderItem


class OrderLineInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)


class OrderCreateSerializer(serializers.Serializer):
    items = OrderLineInputSerializer(many=True, allow_empty=False)

    def validate_items(self, items):
        product_ids = [item["product_id"] for item in items]
        if len(product_ids) != len(set(product_ids)):
            raise serializers.ValidationError(
                "A product can only appear once in an order."
            )
        return items


class OrderItemSerializer(serializers.ModelSerializer):
    product_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = OrderItem
        fields = (
            "order_item_id",
            "product_id",
            "product_title",
            "quantity",
            "unit_price",
            "line_total",
            "status",
            "created_at",
        )
        read_only_fields = fields


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = (
            "order_id",
            "status",
            "total_amount",
            "items",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class MerchantOrderItemSerializer(OrderItemSerializer):
    order_id = serializers.IntegerField(read_only=True)
    order_created_at = serializers.DateTimeField(
        source="order.created_at",
        read_only=True,
    )

    class Meta(OrderItemSerializer.Meta):
        fields = OrderItemSerializer.Meta.fields + (
            "order_id",
            "order_created_at",
        )


class OrderItemStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=OrderItem.Status.choices)
