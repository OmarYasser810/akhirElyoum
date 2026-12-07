from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from products.models import Category, Item
from .models import Merchant


class MerchantProductViewsTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            email="merchant@example.com",
            password="SecurePassword123!",
            phone="1000000001",
            role=user_model.Role.MERCHANT,
        )
        self.merchant = Merchant.objects.create(
            user=self.user,
            business_name="Example store",
            tax_number="TAX-1001",
        )
        other_user = user_model.objects.create_user(
            email="other@example.com",
            password="SecurePassword123!",
            phone="1000000002",
            role=user_model.Role.MERCHANT,
        )
        self.other_merchant = Merchant.objects.create(
            user=other_user,
            business_name="Other store",
            tax_number="TAX-1002",
        )
        self.category = Category.objects.create(
            name_en="Food",
            name_ar="Food",
            icon="food",
        )
        self.item = Item.objects.create(
            merchant=self.merchant,
            category=self.category,
            title="Apples",
            photo_url="https://example.com/apples.jpg",
            base_price="10.00",
            current_price="8.00",
            qty_available=5,
            gamma="0.50",
        )
        self.client.force_login(self.user)

    def product_data(self, **overrides):
        data = {
            "category": self.category.pk,
            "title": "Oranges",
            "photo_url": "https://example.com/oranges.jpg",
            "base_price": "12.00",
            "current_price": "9.00",
            "qty_available": "7",
            "expires_at": "",
            "gamma": "0.60",
        }
        data.update(overrides)
        return data

    def test_create_product_assigns_current_merchant(self):
        response = self.client.post(
            reverse("product_create"),
            self.product_data(expires_at="2026-12-31T12:30"),
        )

        self.assertRedirects(response, reverse("merchant_dashboard"))
        item = Item.objects.get(title="Oranges")
        self.assertEqual(item.merchant, self.merchant)
        self.assertIsNotNone(item.expires_at)

    def test_dashboard_sends_merchant_without_profile_to_setup(self):
        user_model = get_user_model()
        new_user = user_model.objects.create_user(
            email="new-merchant@example.com",
            password="SecurePassword123!",
            phone="1000000003",
            role=user_model.Role.MERCHANT,
        )
        self.client.force_login(new_user)

        response = self.client.get(reverse("merchant_dashboard"))

        self.assertRedirects(response, reverse("merchant_profile_setup"))

    def test_profile_setup_creates_merchant_profile(self):
        user_model = get_user_model()
        new_user = user_model.objects.create_user(
            email="setup-merchant@example.com",
            password="SecurePassword123!",
            phone="1000000004",
            role=user_model.Role.MERCHANT,
        )
        self.client.force_login(new_user)

        response = self.client.post(
            reverse("merchant_profile_setup"),
            {"business_name": "New store", "tax_number": "TAX-1003"},
        )

        self.assertRedirects(response, reverse("merchant_dashboard"))
        self.assertTrue(Merchant.objects.filter(user=new_user).exists())

    def test_owner_can_edit_and_delete_product(self):
        response = self.client.post(
            reverse("product_update", args=[self.item.item_id]),
            self.product_data(title="Green apples"),
        )
        self.assertRedirects(response, reverse("merchant_dashboard"))
        self.item.refresh_from_db()
        self.assertEqual(self.item.title, "Green apples")

        response = self.client.post(
            reverse("product_delete", args=[self.item.item_id]),
        )
        self.assertRedirects(response, reverse("merchant_dashboard"))
        self.assertFalse(Item.objects.filter(item_id=self.item.item_id).exists())

    def test_merchant_cannot_edit_or_delete_another_merchants_product(self):
        other_item = Item.objects.create(
            merchant=self.other_merchant,
            category=self.category,
            title="Other product",
            photo_url="https://example.com/other.jpg",
            base_price="10.00",
            current_price="8.00",
            qty_available=5,
            gamma="0.50",
        )

        for route in (
            reverse("product_update", args=[other_item.item_id]),
            reverse("product_delete", args=[other_item.item_id]),
        ):
            response = self.client.post(route, self.product_data())
            self.assertEqual(response.status_code, 404)

        self.assertTrue(Item.objects.filter(item_id=other_item.item_id).exists())
