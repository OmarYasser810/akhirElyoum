from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Merchant
from products.models import Category, Item
from .models import Order, OrderItem


class OrderEndpointTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.customer = user_model.objects.create_user(
            email="customer@example.com",
            password="StrongTestPassword123!",
            phone="+15550000100",
            full_name="Test Customer",
            role=user_model.Role.CUSTOMER,
        )
        self.other_customer = user_model.objects.create_user(
            email="other-customer@example.com",
            password="StrongTestPassword123!",
            phone="+15550000101",
            full_name="Other Customer",
            role=user_model.Role.CUSTOMER,
        )
        self.merchant_one = self._create_merchant(
            "merchant-one@example.com",
            "+15550000102",
            "Order Bakery One",
            "ORDER-TAX-1",
        )
        self.merchant_two = self._create_merchant(
            "merchant-two@example.com",
            "+15550000103",
            "Order Bakery Two",
            "ORDER-TAX-2",
        )
        self.category = Category.objects.create(
            name_en="Order Bakery",
            name_ar="Order Bakery",
        )
        self.product_one = self._create_product(
            self.merchant_one,
            "Order Bread One",
            "10.00",
        )
        self.product_two = self._create_product(
            self.merchant_two,
            "Order Bread Two",
            "20.00",
        )
        self.customer_client = APIClient()
        self.customer_client.force_authenticate(user=self.customer)
        self.order_list_url = reverse("order_list_create")

    def _create_merchant(self, email, phone, business_name, tax_number):
        user_model = get_user_model()
        user = user_model.objects.create_user(
            email=email,
            password="StrongTestPassword123!",
            phone=phone,
            full_name=business_name,
            role=user_model.Role.MERCHANT,
        )
        return Merchant.objects.create(
            user=user,
            business_name=business_name,
            tax_number=tax_number,
            status=Merchant.Status.APPROVED,
        )

    def _create_product(
        self,
        merchant,
        title,
        price,
        *,
        quantity=5,
        expires_at=None,
    ):
        return Item.objects.create(
            merchant=merchant,
            category=self.category,
            title=title,
            cost_price=price,
            base_price=price,
            current_price=price,
            qty_available=quantity,
            expires_at=expires_at or timezone.now() + timedelta(days=1),
        )

    def _create_order(self, items=None):
        if items is None:
            items = [{"product_id": self.product_one.item_id, "quantity": 1}]
        return self.customer_client.post(
            self.order_list_url,
            {"items": items},
            format="json",
        )

    def _update_item_status(self, client, order_item_id, target_status):
        return client.patch(
            reverse(
                "update_order_item_status",
                kwargs={"order_item_id": order_item_id},
            ),
            {"status": target_status},
            format="json",
        )

    def test_customer_can_create_multi_merchant_order_and_stock_is_reserved(self):
        response = self._create_order(
            [
                {"product_id": self.product_one.item_id, "quantity": 2},
                {"product_id": self.product_two.item_id, "quantity": 1},
            ]
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], Order.Status.PENDING)
        self.assertEqual(response.json()["total_amount"], "40.00")
        self.assertEqual(len(response.json()["items"]), 2)
        self.product_one.refresh_from_db()
        self.product_two.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 3)
        self.assertEqual(self.product_two.qty_available, 4)

    def test_failed_order_does_not_reserve_any_stock(self):
        response = self._create_order(
            [
                {"product_id": self.product_one.item_id, "quantity": 1},
                {"product_id": self.product_two.item_id, "quantity": 99},
            ]
        )

        self.assertEqual(response.status_code, 409)
        self.product_one.refresh_from_db()
        self.product_two.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 5)
        self.assertEqual(self.product_two.qty_available, 5)
        self.assertFalse(Order.objects.exists())

    def test_order_rejects_expired_product_without_reserving_stock(self):
        self.product_two.expires_at = timezone.now() - timedelta(seconds=1)
        self.product_two.save(update_fields=("expires_at",))

        response = self._create_order(
            [
                {"product_id": self.product_one.item_id, "quantity": 1},
                {"product_id": self.product_two.item_id, "quantity": 1},
            ]
        )

        self.assertEqual(response.status_code, 400)
        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 5)
        self.assertFalse(Order.objects.exists())

    def test_only_customers_can_create_and_view_orders(self):
        self.customer_client.force_authenticate(user=self.merchant_one.user)

        create_response = self._create_order()
        list_response = self.customer_client.get(self.order_list_url)

        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(list_response.status_code, 403)

    def test_customers_only_see_their_own_orders(self):
        create_response = self._create_order()
        order_id = create_response.json()["order_id"]
        other_client = APIClient()
        other_client.force_authenticate(user=self.other_customer)

        other_list = other_client.get(self.order_list_url)
        other_detail = other_client.get(
            reverse("order_detail", kwargs={"order_id": order_id}),
        )

        self.assertEqual(other_list.json(), [])
        self.assertEqual(other_detail.status_code, 404)

    def test_merchants_only_see_their_own_order_items(self):
        response = self._create_order(
            [
                {"product_id": self.product_one.item_id, "quantity": 1},
                {"product_id": self.product_two.item_id, "quantity": 1},
            ]
        )
        order_items = response.json()["items"]
        merchant_one_client = APIClient()
        merchant_one_client.force_authenticate(user=self.merchant_one.user)
        merchant_two_client = APIClient()
        merchant_two_client.force_authenticate(user=self.merchant_two.user)

        merchant_one_items = merchant_one_client.get(
            reverse("merchant_order_items"),
        ).json()
        merchant_two_items = merchant_two_client.get(
            reverse("merchant_order_items"),
        ).json()

        self.assertEqual(len(merchant_one_items), 1)
        self.assertEqual(len(merchant_two_items), 1)
        self.assertEqual(
            merchant_one_items[0]["product_id"],
            self.product_one.item_id,
        )
        self.assertEqual(
            merchant_two_items[0]["product_id"],
            self.product_two.item_id,
        )
        self.assertEqual(len(order_items), 2)

    def test_merchant_status_transitions_and_order_status_summary(self):
        response = self._create_order()
        order_id = response.json()["order_id"]
        order_item_id = response.json()["items"][0]["order_item_id"]
        merchant_client = APIClient()
        merchant_client.force_authenticate(user=self.merchant_one.user)

        confirmed = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CONFIRMED,
        )
        order_after_confirm = self.customer_client.get(
            reverse("order_detail", kwargs={"order_id": order_id}),
        )
        completed = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.COMPLETED,
        )
        cancelled_after_completion = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CANCELLED,
        )

        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(
            order_after_confirm.json()["status"],
            Order.Status.CONFIRMED,
        )
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(cancelled_after_completion.status_code, 400)
        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 4)

    def test_merchant_cannot_change_another_merchants_order_item(self):
        response = self._create_order(
            [{"product_id": self.product_two.item_id, "quantity": 1}],
        )
        order_item_id = response.json()["items"][0]["order_item_id"]
        merchant_client = APIClient()
        merchant_client.force_authenticate(user=self.merchant_one.user)

        update_response = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CONFIRMED,
        )

        self.assertEqual(update_response.status_code, 404)

    def test_customer_cannot_cancel_after_a_merchant_confirms(self):
        response = self._create_order()
        order_id = response.json()["order_id"]
        order_item_id = response.json()["items"][0]["order_item_id"]
        merchant_client = APIClient()
        merchant_client.force_authenticate(user=self.merchant_one.user)
        confirmed = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CONFIRMED,
        )

        cancel_response = self.customer_client.post(
            reverse("cancel_order", kwargs={"order_id": order_id}),
        )

        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(cancel_response.status_code, 400)
        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 4)

    def test_merchant_can_cancel_confirmed_item_and_restore_stock(self):
        response = self._create_order(
            [{"product_id": self.product_one.item_id, "quantity": 2}],
        )
        order_item_id = response.json()["items"][0]["order_item_id"]
        merchant_client = APIClient()
        merchant_client.force_authenticate(user=self.merchant_one.user)
        self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CONFIRMED,
        )

        cancel_response = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CANCELLED,
        )

        self.assertEqual(cancel_response.status_code, 200)
        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 5)

    def test_ordered_product_cannot_be_hard_deleted(self):
        self._create_order()
        merchant_client = APIClient()
        merchant_client.force_authenticate(user=self.merchant_one.user)

        response = merchant_client.delete(
            reverse(
                "manage_product",
                kwargs={"item_id": self.product_one.item_id},
            ),
        )

        self.assertEqual(response.status_code, 409)
        self.assertTrue(
            Item.objects.filter(item_id=self.product_one.item_id).exists()
        )

    def test_customer_cancellation_restocks_once_and_updates_total(self):
        response = self._create_order(
            [
                {"product_id": self.product_one.item_id, "quantity": 2},
                {"product_id": self.product_two.item_id, "quantity": 1},
            ]
        )
        order_id = response.json()["order_id"]
        cancel_url = reverse("cancel_order", kwargs={"order_id": order_id})

        cancelled = self.customer_client.post(cancel_url)
        repeated_cancel = self.customer_client.post(cancel_url)

        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], Order.Status.CANCELLED)
        self.assertEqual(cancelled.json()["total_amount"], "0.00")
        self.assertEqual(repeated_cancel.status_code, 400)
        self.product_one.refresh_from_db()
        self.product_two.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 5)
        self.assertEqual(self.product_two.qty_available, 5)

    def test_merchant_cancellation_restocks_once(self):
        response = self._create_order(
            [{"product_id": self.product_one.item_id, "quantity": 2}],
        )
        order_item_id = response.json()["items"][0]["order_item_id"]
        merchant_client = APIClient()
        merchant_client.force_authenticate(user=self.merchant_one.user)

        cancelled = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CANCELLED,
        )
        repeated_cancel = self._update_item_status(
            merchant_client,
            order_item_id,
            OrderItem.Status.CANCELLED,
        )

        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(repeated_cancel.status_code, 400)
        self.product_one.refresh_from_db()
        self.assertEqual(self.product_one.qty_available, 5)
