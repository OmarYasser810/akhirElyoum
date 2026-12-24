from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from accounts.models import Merchant


class Category(models.Model):
    name_en = models.CharField(max_length=120, unique=True)
    name_ar = models.CharField(max_length=120, unique=True)
    icon = models.CharField(max_length=255, blank=True)
    is_restricted = models.BooleanField(default=False)

    class Meta:
        db_table = "categories"

    def __str__(self):
        return self.name_en


class Item(models.Model):
    item_id = models.BigAutoField(primary_key=True)
    merchant = models.ForeignKey(
        Merchant,
        on_delete=models.CASCADE,
        related_name="items",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="items",
    )
    title = models.CharField(max_length=150)
    photo_url = models.TextField(blank=True)
    cost_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    current_price = models.DecimalField(max_digits=10, decimal_places=2)
    qty_available = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField(default=0)
    demand_score = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        db_table = "items"
        ordering = ("expires_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(demand_score__lte=100),
                name="item_demand_score_max_100",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(cost_price__isnull=True)
                    | (
                        models.Q(cost_price__gte=0)
                        & models.Q(base_price__gte=models.F("cost_price"))
                        & models.Q(current_price__gte=models.F("cost_price"))
                    )
                ),
                name="item_prices_not_below_cost",
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def demand(self):
        if self.demand_score == 0:
            return "none"
        if self.demand_score < 40:
            return "low"
        if self.demand_score < 70:
            return "medium"
        return "high"


class PriceHistory(models.Model):
    price_id = models.BigAutoField(primary_key=True)
    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name="price_history",
    )
    price_from = models.DecimalField(max_digits=10, decimal_places=2)
    price_to = models.DecimalField(max_digits=10, decimal_places=2)
    computed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "price_history"
        ordering = ("-computed_at",)
