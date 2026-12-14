from django.contrib import admin

from .models import Category, Item, PriceHistory


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name_en", "name_ar", "is_restricted")
    list_filter = ("is_restricted",)
    search_fields = ("name_en", "name_ar")


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("title", "merchant", "category", "current_price", "qty_available", "expires_at")
    list_filter = ("category", "expires_at")
    search_fields = ("title", "merchant__business_name")


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    list_display = ("item", "price_from", "price_to", "computed_at")
    list_filter = ("computed_at",)
    search_fields = ("item__title",)
