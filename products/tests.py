from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Merchant, User
from .models import Category, Item, PriceHistory


class CategoryModelTests(TestCase):
    def test_create_category(self):
        category = Category.objects.create(
            name_en="Bakery",
            name_ar="مخبوزات",
            icon="bakery",
            is_restricted=True,
        )

        self.assertEqual(str(category), "Bakery")
        self.assertTrue(category.is_restricted)

    def test_is_restricted_defaults_to_false(self):
        category = Category.objects.create(
            name_en="Produce",
            name_ar="خضروات",
        )

        self.assertFalse(category.is_restricted)


class ItemAndPriceHistoryModelTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(
            email="merchant@example.com",
            password="test-password",
            phone="01000000000",
            full_name="Test Merchant",
            role=User.Role.MERCHANT,
        )
        self.merchant = Merchant.objects.create(
            user=user,
            business_name="Test Bakery",
            tax_number="TAX-123",
        )
        self.category = Category.objects.create(
            name_en="Bakery",
            name_ar="مخبوزات",
        )

    def test_create_item_and_price_history(self):
        item = Item.objects.create(
            merchant=self.merchant,
            category=self.category,
            title="Croissant",
            photo_url="https://example.com/croissant.jpg",
            base_price="50.00",
            current_price="35.00",
            qty_available=8,
            expires_at=timezone.now() + timedelta(hours=6),
            gamma="1.20",
        )
        history = PriceHistory.objects.create(
            item=item,
            price_from="40.00",
            price_to="35.00",
        )

        self.assertEqual(str(item), "Croissant")
        self.assertIsNotNone(item.created_at)
        self.assertEqual(item.price_history.get(), history)


class ProductManagementAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="approved@example.com",
            password="test-password",
            phone="01000000001",
            full_name="Approved Merchant",
            role=User.Role.MERCHANT,
        )
        self.merchant = Merchant.objects.create(
            user=self.user,
            business_name="Approved Bakery",
            tax_number="TAX-APPROVED",
            status=Merchant.Status.APPROVED,
        )
        self.category = Category.objects.create(
            name_en="Produce",
            name_ar="خضروات",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.payload = {
            "category": self.category.pk,
            "title": "Fresh apples",
            "base_price": "25.50",
            "qty_available": 10,
            "expires_at": (timezone.now() + timedelta(days=1)).isoformat(),
            "gamma": "1.20",
        }

    def test_create_product_sets_current_price_to_base_price(self):
        response = self.client.post(
            "/api/products/",
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["current_price"], "25.50")
        self.assertEqual(
            Item.objects.get(item_id=response.data["item_id"]).merchant,
            self.merchant,
        )

    def test_merchant_inventory_returns_only_their_products(self):
        own_product = Item.objects.create(
            merchant=self.merchant,
            category=self.category,
            title="My apples",
            base_price="25.50",
            current_price="25.50",
            qty_available=10,
            expires_at=timezone.now() + timedelta(days=1),
            gamma="1.20",
        )
        other_user = User.objects.create_user(
            email="inventory-other@example.com",
            password="test-password",
            phone="01000000003",
            full_name="Other Merchant",
            role=User.Role.MERCHANT,
        )
        other_merchant = Merchant.objects.create(
            user=other_user,
            business_name="Other Bakery",
            tax_number="TAX-INVENTORY-OTHER",
            status=Merchant.Status.APPROVED,
        )
        Item.objects.create(
            merchant=other_merchant,
            category=self.category,
            title="Their apples",
            base_price="30.00",
            current_price="30.00",
            qty_available=5,
            expires_at=timezone.now() + timedelta(days=1),
            gamma="1.20",
        )

        response = self.client.get("/api/merchant/inventory/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [product["item_id"] for product in response.data],
            [own_product.item_id],
        )

    def test_non_merchant_cannot_view_merchant_inventory(self):
        customer = User.objects.create_user(
            email="inventory-customer@example.com",
            password="test-password",
            phone="01000000004",
            full_name="Inventory Customer",
        )
        self.client.force_authenticate(user=customer)

        response = self.client.get("/api/merchant/inventory/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["detail"], "Merchant access required.")

    def test_update_and_delete_owned_product(self):
        product = Item.objects.create(
            merchant=self.merchant,
            category=self.category,
            title="Apples",
            base_price="25.50",
            current_price="25.50",
            qty_available=10,
            expires_at=timezone.now() + timedelta(days=1),
            gamma="1.20",
        )

        update_response = self.client.patch(
            f"/api/products/{product.item_id}/",
            {"title": "Green apples"},
            format="json",
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.data["title"], "Green apples")

        delete_response = self.client.delete(
            f"/api/products/{product.item_id}/",
        )
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(Item.objects.filter(item_id=product.item_id).exists())

    def test_unapproved_merchant_cannot_create_products(self):
        self.merchant.status = Merchant.Status.PENDING
        self.merchant.save(update_fields=["status"])

        response = self.client.post(
            "/api/products/",
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Item.objects.exists())

    def test_staff_user_cannot_create_products_without_merchant_role(self):
        self.user.role = User.Role.CUSTOMER
        self.user.is_staff = True
        self.user.save(update_fields=["role", "is_staff"])

        response = self.client.post(
            "/api/products/",
            self.payload,
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["detail"], "Merchant access required.")

    def test_merchant_cannot_update_another_merchants_product(self):
        other_user = User.objects.create_user(
            email="other@example.com",
            password="test-password",
            phone="01000000002",
            full_name="Other Merchant",
            role=User.Role.MERCHANT,
        )
        other_merchant = Merchant.objects.create(
            user=other_user,
            business_name="Other Bakery",
            tax_number="TAX-OTHER",
            status=Merchant.Status.APPROVED,
        )
        product = Item.objects.create(
            merchant=other_merchant,
            category=self.category,
            title="Other apples",
            base_price="25.50",
            current_price="25.50",
            qty_available=10,
            expires_at=timezone.now() + timedelta(days=1),
            gamma="1.20",
        )

        response = self.client.patch(
            f"/api/products/{product.item_id}/",
            {"title": "Changed"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        product.refresh_from_db()
        self.assertEqual(product.title, "Other apples")
