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
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    current_price = models.DecimalField(max_digits=10, decimal_places=2)
    qty_available = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    gamma = models.DecimalField(max_digits=3, decimal_places=2)

    class Meta:
        db_table = "items"
        ordering = ("expires_at",)

    def __str__(self):
        return self.title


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
