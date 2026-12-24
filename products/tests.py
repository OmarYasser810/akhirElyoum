from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Merchant
from .models import Category, Item


class ProductEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.category = Category.objects.create(
            name_en="Bakery",
            name_ar="Bakery",
        )
        user_model = get_user_model()
        self.merchant_user = user_model.objects.create_user(
            email="merchant@example.com",
            password="StrongTestPassword123!",
            phone="+15550000001",
            full_name="Approved Merchant",
            role=user_model.Role.MERCHANT,
        )
        self.merchant = Merchant.objects.create(
            user=self.merchant_user,
            business_name="Approved Bakery",
            tax_number="TAX-APPROVED",
            status=Merchant.Status.APPROVED,
        )
        self.url = reverse("product_list")

    def _product(
        self,
        merchant,
        *,
        expires_at=None,
        qty_available=2,
        category=None,
        title="Bread",
        price="10.00",
        cost_price=None,
    ):
        return Item.objects.create(
            merchant=merchant,
            category=category or self.category,
            title=title,
            cost_price=cost_price,
            base_price=price,
            current_price=price,
            qty_available=qty_available,
            expires_at=expires_at or timezone.now() + timedelta(days=1),
        )

    def _pricing_payload(
        self,
        product,
        *,
        min_discount="0.100",
        max_discount="0.500",
    ):
        return {
            "product_id": product.item_id,
            "min_discount": min_discount,
            "max_discount": max_discount,
            "demand_score": "0.500",
        }

    def test_public_catalog_only_returns_in_stock_unexpired_products(self):
        visible_product = self._product(self.merchant)
        self._product(self.merchant, qty_available=0)
        self._product(
            self.merchant,
            expires_at=timezone.now() - timedelta(seconds=1),
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["item_id"] for item in response.json()],
            [visible_product.item_id],
        )

    def test_public_catalog_filters_and_orders_products(self):
        cheaper_match = self._product(
            self.merchant,
            title="Rye Bread",
            price="8.00",
        )
        higher_match = self._product(
            self.merchant,
            title="Rye Loaf",
            price="10.00",
        )
        self._product(self.merchant, title="Cake", price="9.00")
        self._product(self.merchant, title="Rye Bread", price="11.00")
        other_category = Category.objects.create(
            name_en="Produce",
            name_ar="Produce",
        )
        self._product(
            self.merchant,
            category=other_category,
            title="Rye Bread",
            price="9.00",
        )

        response = self.client.get(
            self.url,
            {
                "category": self.category.pk,
                "search": "rye",
                "min_price": "8.00",
                "max_price": "10.00",
                "ordering": "-current_price",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["item_id"] for item in response.json()],
            [higher_match.item_id, cheaper_match.item_id],
        )

    def test_catalog_rejects_invalid_price_range(self):
        response = self.client.get(
            self.url,
            {"min_price": "20.00", "max_price": "10.00"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("min_price", response.json())

    def test_public_product_detail_returns_product(self):
        product = self._product(self.merchant)

        response = self.client.get(
            reverse("manage_product", kwargs={"item_id": product.item_id}),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["item_id"], product.item_id)
        self.assertEqual(response.json()["title"], product.title)

    def test_public_product_detail_hides_unavailable_products(self):
        product = self._product(self.merchant, qty_available=0)

        response = self.client.get(
            reverse("manage_product", kwargs={"item_id": product.item_id}),
        )

        self.assertEqual(response.status_code, 404)

    def test_approved_merchant_can_create_product(self):
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            self.url,
            {
                "category": self.category.pk,
                "title": "Fresh Bread",
                "cost_price": "8.00",
                "base_price": "12.50",
                "qty_available": 4,
                "expires_at": (timezone.now() + timedelta(days=1)).isoformat(),
                "demand_score": 75,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["current_price"], "12.50")
        self.assertEqual(response.json()["cost_price"], "8.00")
        self.assertEqual(response.json()["demand"], "high")
        self.assertEqual(response.json()["demand_score"], 75)

    def test_new_product_requires_cost_price(self):
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            self.url,
            {
                "category": self.category.pk,
                "title": "Fresh Bread",
                "base_price": "12.50",
                "qty_available": 4,
                "expires_at": (timezone.now() + timedelta(days=1)).isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("cost_price", response.json())

    def test_product_rejects_negative_price_and_quantities(self):
        self.client.force_authenticate(user=self.merchant_user)
        expires_at = (timezone.now() + timedelta(days=1)).isoformat()
        base_payload = {
            "category": self.category.pk,
            "title": "Fresh Bread",
            "cost_price": "5.00",
            "base_price": "10.00",
            "qty_available": 4,
            "expires_at": expires_at,
        }

        negative_price = self.client.post(
            self.url,
            {**base_payload, "base_price": "-1.00"},
            format="json",
        )
        negative_available = self.client.post(
            self.url,
            {**base_payload, "qty_available": -1},
            format="json",
        )
        negative_quantity = self.client.post(
            self.url,
            {**base_payload, "quantity": -1},
            format="json",
        )

        self.assertEqual(negative_price.status_code, 400)
        self.assertIn("base_price", negative_price.json())
        self.assertEqual(negative_available.status_code, 400)
        self.assertIn("qty_available", negative_available.json())
        self.assertEqual(negative_quantity.status_code, 400)
        self.assertIn("quantity", negative_quantity.json())

    def test_new_product_rejects_zero_available_quantity(self):
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            self.url,
            {
                "category": self.category.pk,
                "title": "Fresh Bread",
                "cost_price": "5.00",
                "base_price": "10.00",
                "qty_available": 0,
                "expires_at": (timezone.now() + timedelta(days=1)).isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("qty_available", response.json())

    def test_product_requires_future_expiration(self):
        self.client.force_authenticate(user=self.merchant_user)
        payload = {
            "category": self.category.pk,
            "title": "Fresh Bread",
            "cost_price": "5.00",
            "base_price": "10.00",
            "qty_available": 4,
        }

        missing_expiration = self.client.post(
            self.url,
            payload,
            format="json",
        )
        expired_listing = self.client.post(
            self.url,
            {
                **payload,
                "expires_at": (timezone.now() - timedelta(seconds=1)).isoformat(),
            },
            format="json",
        )

        self.assertEqual(missing_expiration.status_code, 400)
        self.assertIn("expires_at", missing_expiration.json())
        self.assertEqual(expired_listing.status_code, 400)
        self.assertIn("expires_at", expired_listing.json())

    def test_base_price_cannot_be_below_cost_price(self):
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            self.url,
            {
                "category": self.category.pk,
                "title": "Fresh Bread",
                "cost_price": "12.50",
                "base_price": "10.00",
                "qty_available": 4,
                "expires_at": (timezone.now() + timedelta(days=1)).isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("base_price", response.json())

    def test_cost_price_is_visible_to_merchant_but_not_public(self):
        product = self._product(self.merchant, cost_price="8.00")

        self.client.force_authenticate(user=self.merchant_user)
        inventory_response = self.client.get(reverse("merchant_inventory"))
        self.client.force_authenticate(user=None)
        detail_response = self.client.get(
            reverse("manage_product", kwargs={"item_id": product.item_id}),
        )

        self.assertEqual(inventory_response.status_code, 200)
        self.assertEqual(inventory_response.json()[0]["cost_price"], "8.00")
        self.assertEqual(detail_response.status_code, 200)
        self.assertNotIn("cost_price", detail_response.json())

    def test_cost_price_cannot_exceed_current_selling_price(self):
        product = self._product(self.merchant)
        product.current_price = "9.00"
        product.save(update_fields=("current_price",))
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.patch(
            reverse("manage_product", kwargs={"item_id": product.item_id}),
            {"cost_price": "10.00"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("cost_price", response.json())

    def test_pricing_rejects_invalid_discount_limits(self):
        product = self._product(self.merchant, cost_price="5.00")
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            reverse("calculate_ai_price"),
            self._pricing_payload(
                product,
                min_discount="0.600",
                max_discount="0.500",
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("min_discount", response.json())

    def test_pricing_rejects_discounts_outside_zero_to_one(self):
        product = self._product(self.merchant)
        self.client.force_authenticate(user=self.merchant_user)

        too_large = self.client.post(
            reverse("calculate_ai_price"),
            self._pricing_payload(product, max_discount="1.001"),
            format="json",
        )
        negative = self.client.post(
            reverse("calculate_ai_price"),
            self._pricing_payload(product, min_discount="-0.001"),
            format="json",
        )

        self.assertEqual(too_large.status_code, 400)
        self.assertIn("max_discount", too_large.json())
        self.assertEqual(negative.status_code, 400)
        self.assertIn("min_discount", negative.json())

    def test_pricing_rejects_discounts_that_would_fall_below_cost(self):
        product = self._product(self.merchant, cost_price="8.00")
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            reverse("calculate_ai_price"),
            self._pricing_payload(
                product,
                min_discount="0.300",
                max_discount="0.500",
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("below its cost", response.json()["detail"])

    def test_pricing_result_stays_within_cost_and_discount_limits(self):
        product = self._product(self.merchant, cost_price="8.00")
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            reverse("calculate_ai_price"),
            self._pricing_payload(product),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(
            Decimal(response.json()["current_price"]),
            Decimal("8.00"),
        )

    def test_pricing_rejects_expired_products(self):
        product = self._product(
            self.merchant,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.post(
            reverse("calculate_ai_price"),
            self._pricing_payload(product),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "Product has expired."})

    def test_pending_merchant_cannot_create_product(self):
        user_model = get_user_model()
        pending_user = user_model.objects.create_user(
            email="pending@example.com",
            password="StrongTestPassword123!",
            phone="+15550000002",
            full_name="Pending Merchant",
            role=user_model.Role.MERCHANT,
        )
        Merchant.objects.create(
            user=pending_user,
            business_name="Pending Bakery",
            tax_number="TAX-PENDING",
        )
        self.client.force_authenticate(user=pending_user)

        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json(),
            {"detail": "Merchant approval is required to manage products."},
        )

    def test_merchant_cannot_manage_another_merchants_product(self):
        other_user = get_user_model().objects.create_user(
            email="other@example.com",
            password="StrongTestPassword123!",
            phone="+15550000003",
            full_name="Other Merchant",
            role=get_user_model().Role.MERCHANT,
        )
        other_merchant = Merchant.objects.create(
            user=other_user,
            business_name="Other Bakery",
            tax_number="TAX-OTHER",
            status=Merchant.Status.APPROVED,
        )
        product = self._product(other_merchant)
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.patch(
            reverse("manage_product", kwargs={"item_id": product.item_id}),
            {"title": "Changed"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)

    def test_merchant_inventory_only_contains_own_products(self):
        own_product = self._product(self.merchant)
        other_user = get_user_model().objects.create_user(
            email="other@example.com",
            password="StrongTestPassword123!",
            phone="+15550000004",
            full_name="Other Merchant",
            role=get_user_model().Role.MERCHANT,
        )
        other_merchant = Merchant.objects.create(
            user=other_user,
            business_name="Other Bakery",
            tax_number="TAX-OTHER-2",
            status=Merchant.Status.APPROVED,
        )
        self._product(other_merchant)
        self.client.force_authenticate(user=self.merchant_user)

        response = self.client.get(reverse("merchant_inventory"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["item_id"] for item in response.json()],
            [own_product.item_id],
        )