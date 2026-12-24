from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from .models import Category, Item


class ProductCatalogQuerySerializer(serializers.Serializer):
    category = serializers.IntegerField(required=False, min_value=1)
    search = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )
    min_price = serializers.DecimalField(
        required=False,
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    max_price = serializers.DecimalField(
        required=False,
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    ordering = serializers.ChoiceField(
        required=False,
        default="expires_at",
        choices=(
            ("expires_at", "Soonest to expire"),
            ("-expires_at", "Latest to expire"),
            ("current_price", "Lowest price"),
            ("-current_price", "Highest price"),
        ),
    )

    def validate(self, attrs):
        min_price = attrs.get("min_price")
        max_price = attrs.get("max_price")
        if min_price is not None and max_price is not None:
            if min_price > max_price:
                raise serializers.ValidationError(
                    {"min_price": "Must not exceed max_price."}
                )
        return attrs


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
    base_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    current_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        read_only=True,
    )
    demand = serializers.CharField(read_only=True)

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
            "quantity",
            "demand_score",
            "demand",
            "created_at",
            "expires_at",
        )
        read_only_fields = ("item_id", "current_price", "demand", "created_at")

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


class MerchantProductSerializer(ProductSerializer):
    cost_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0"),
    )

    class Meta(ProductSerializer.Meta):
        fields = ProductSerializer.Meta.fields + ("cost_price",)

    def validate(self, attrs):
        cost_price = attrs.get(
            "cost_price",
            self.instance.cost_price if self.instance is not None else None,
        )
        if cost_price is not None:
            base_price = attrs.get(
                "base_price",
                self.instance.base_price if self.instance is not None else None,
            )
            current_price = (
                self.instance.current_price
                if self.instance is not None
                else base_price
            )
            if base_price is not None and base_price < cost_price:
                raise serializers.ValidationError(
                    {"base_price": "Must not be lower than cost_price."}
                )
            if current_price is not None and current_price < cost_price:
                raise serializers.ValidationError(
                    {"cost_price": "Cannot exceed the current selling price."}
                )
        return attrs
