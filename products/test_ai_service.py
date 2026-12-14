import json
from datetime import datetime, timedelta, timezone as datetime_timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.urls import resolve
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate

from .ai_service import (
    ProductExpiredError,
    calculate_item_price,
    calculate_price,
)
from .views import calculate_ai_price


PAYLOAD = {
    "product_id": 1,
    "base_price": "100.00",
    "remaining_hours": "4",
    "total_hours": "8",
    "min_discount": "0.300",
    "max_discount": "0.700",
    "quantity": 20,
    "demand_score": "0.600",
    "gamma": "1.50",
}


class AIServiceTests(SimpleTestCase):
    @override_settings(USE_MOCK_AI=True)
    def test_mock_adapter_marks_result_and_calculates_price(self):
        result = calculate_price(PAYLOAD)

        self.assertEqual(result["current_price"], Decimal("55.86"))
        self.assertEqual(result["discount_percentage"], Decimal("44.14"))
        self.assertEqual(result["source"], "mock")

    @override_settings(
        USE_MOCK_AI=False,
        AI_BASE_URL="http://127.0.0.1:8001/",
    )
    @patch("products.ai_service.urlopen")
    def test_real_adapter_posts_payload_to_fastapi(self, mock_urlopen):
        mock_urlopen.return_value.__enter__.return_value.read.return_value = (
            b'{"current_price":55.86,"discount_percentage":44.14,"status":"available"}'
        )

        result = calculate_price(PAYLOAD)

        request = mock_urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "http://127.0.0.1:8001/pricing/calculate",
        )
        self.assertEqual(json.loads(request.data)["product_id"], 1)
        self.assertEqual(result["source"], "ai")
        self.assertEqual(result["current_price"], Decimal("55.86"))

    @override_settings(
        USE_MOCK_AI=False,
        AI_BASE_URL="http://127.0.0.1:8001/",
    )
    @patch("products.ai_service.timezone.now")
    @patch("products.ai_service.urlopen")
    def test_calculate_item_price_sends_expiration_hours_and_product_details(
        self,
        mock_urlopen,
        mock_now,
    ):
        mock_urlopen.return_value.__enter__.return_value.read.return_value = (
            b'{"current_price":55.86,"discount_percentage":44.14,"status":"available"}'
        )
        created_at = datetime(2026, 12, 14, 8, tzinfo=datetime_timezone.utc)
        mock_now.return_value = datetime(
            2026, 12, 14, 20, tzinfo=datetime_timezone.utc
        )
        item = SimpleNamespace(
            item_id=7,
            base_price=Decimal("100.00"),
            qty_available=12,
            gamma=Decimal("1.50"),
            created_at=created_at,
            expires_at=datetime(2026, 12, 16, 8, tzinfo=datetime_timezone.utc),
        )
        options = {
            "min_discount": Decimal("0.300"),
            "max_discount": Decimal("0.700"),
            "demand_score": Decimal("0.600"),
        }

        calculate_item_price(item, options)

        request = mock_urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "http://127.0.0.1:8001/pricing/calculate",
        )
        payload = json.loads(request.data)
        self.assertEqual(payload["product_id"], 7)
        self.assertEqual(payload["base_price"], 100.0)
        self.assertEqual(payload["remaining_hours"], 36.0)
        self.assertEqual(payload["total_hours"], 48.0)
        self.assertEqual(payload["quantity"], 12)
        self.assertEqual(payload["gamma"], 1.5)
        self.assertEqual(payload["min_discount"], 0.3)
        self.assertEqual(payload["max_discount"], 0.7)
        self.assertEqual(payload["demand_score"], 0.6)

    @patch("products.ai_service.timezone.now")
    @patch("products.ai_service.calculate_price")
    def test_calculate_item_price_rejects_expired_products(
        self,
        mock_calculate_price,
        mock_now,
    ):
        now = datetime(2026, 12, 14, 20, tzinfo=datetime_timezone.utc)
        mock_now.return_value = now
        item = SimpleNamespace(
            item_id=7,
            created_at=now - timedelta(hours=8),
            expires_at=now,
        )

        with self.assertRaises(ProductExpiredError):
            calculate_item_price(item, {})

        mock_calculate_price.assert_not_called()

    def test_django_pricing_route_checks_ai_discount_limits(self):
        self.assertEqual(
            resolve("/api/products/pricing/calculate/").url_name,
            "calculate_ai_price",
        )
        request = APIRequestFactory().post(
            "/api/products/pricing/calculate/",
            PAYLOAD,
            format="json",
        )
        force_authenticate(
            request,
            user=SimpleNamespace(is_authenticated=True),
        )
        result = {
            "current_price": Decimal("20.00"),
            "discount_percentage": Decimal("80.00"),
            "status": "available",
            "source": "ai",
        }

        product = SimpleNamespace(
            item_id=1,
            base_price=Decimal("100.00"),
            created_at=timezone.now(),
            expires_at=timezone.now() + timedelta(hours=8),
        )
        with (
            patch("products.views.Item.objects.get", return_value=product),
            patch("products.views.calculate_item_price", return_value=result),
        ):
            response = calculate_ai_price(request)

        self.assertEqual(response.status_code, 502)
