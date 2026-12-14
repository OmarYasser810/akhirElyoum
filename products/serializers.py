from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from .models import Category, Item


class PricingCalculationSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    min_discount = serializers.DecimalField(
        max_digits=4,
        decimal_places=3,
        min_value=Decimal("0"),
        max_value=Decimal("1"),
    )
    max_discount = serializers.DecimalField(
        max_digits=4,
        decimal_places=3,
        min_value=Decimal("0"),
        max_value=Decimal("1"),
    )
    demand_score = serializers.DecimalField(
        max_digits=4,
        decimal_places=3,
        min_value=Decimal("0"),
        max_value=Decimal("1"),
    )

    def validate(self, attrs):
        if attrs["min_discount"] > attrs["max_discount"]:
            raise serializers.ValidationError(
                {"min_discount": "Must not exceed max_discount."}
            )
        return attrs


class ProductSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
    )
    current_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = Item
        fields = (
            "item_id",
            "category",
            "title",
            "photo_url",
            "base_price",
            "current_price",
            "qty_available",
            "expires_at",
            "gamma",
        )
        read_only_fields = ("item_id", "current_price")

    def validate_base_price(self, value):
        if self.instance and value < self.instance.current_price:
            raise serializers.ValidationError(
                "Base price cannot be lower than the current selling price."
            )
        return value

    def validate_qty_available(self, value):
        if self.instance is None and value < 1:
            raise serializers.ValidationError(
                "New products must have at least one item in stock."
            )
        return value

    def validate_expires_at(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError("Expiration must be in the future.")
        return value

    def create(self, validated_data):
        validated_data["current_price"] = validated_data["base_price"]
        return super().create(validated_data)
