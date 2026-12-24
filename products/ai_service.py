import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone


class AIServiceError(Exception):
    pass


class AIServiceUnavailable(AIServiceError):
    pass


class AIServiceResponseError(AIServiceError):
    pass


class ProductExpiredError(Exception):
    pass


class InvalidProductLifetimeError(Exception):
    pass


class InvalidProductPriceError(Exception):
    pass


def calculate_item_price(item, pricing_options):
    now = timezone.now()
    total_time = item.expires_at - item.created_at
    remaining_time = item.expires_at - now

    if remaining_time <= timedelta(0):
        raise ProductExpiredError("Product has expired.")
    if total_time <= timedelta(0):
        raise InvalidProductLifetimeError(
            "Product expiration must be after its listing time."
        )
    if item.base_price <= 0:
        raise InvalidProductPriceError("Product base price must be greater than zero.")

    payload = {
        "product_id": item.item_id,
        "base_price": item.base_price,
        "remaining_hours": _timedelta_to_hours(remaining_time),
        "total_hours": _timedelta_to_hours(total_time),
        "min_discount": pricing_options["min_discount"],
        "max_discount": pricing_options["max_discount"],
        "quantity": item.qty_available,
        "demand_score": pricing_options["demand_score"],
    }
    return calculate_price(payload)


def _timedelta_to_hours(value):
    total_seconds = (
        Decimal(value.days * 86400 + value.seconds)
        + Decimal(value.microseconds) / Decimal("1000000")
    )
    return total_seconds / Decimal("3600")


def calculate_price(payload):
    if settings.USE_MOCK_AI:
        return _mock_calculate_price(payload)

    url = f"{settings.AI_BASE_URL.rstrip('/')}/pricing/calculate"
    request_payload = {
        key: float(value) if isinstance(value, Decimal) else value
        for key, value in payload.items()
    }
    request = Request(
        url,
        data=json.dumps(request_payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=5) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise AIServiceUnavailable("Could not reach the AI pricing service.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AIServiceResponseError(
            "The AI pricing service returned invalid JSON."
        ) from exc

    return _validate_response(response_data, source="ai")


def _mock_calculate_price(payload):
    base_price = Decimal(payload["base_price"])
    remaining_hours = Decimal(payload["remaining_hours"])
    total_hours = Decimal(payload["total_hours"])
    min_discount = Decimal(payload["min_discount"])
    max_discount = Decimal(payload["max_discount"])

    elapsed_fraction = (total_hours - remaining_hours) / total_hours
    discount_fraction = min_discount + (
        (max_discount - min_discount) * elapsed_fraction
    )
    current_price = (base_price * (1 - discount_fraction)).quantize(
        Decimal("0.01")
    )
    discount_percentage = (
        (1 - current_price / base_price) * Decimal("100")
    ).quantize(Decimal("0.01"))
    return {
        "current_price": current_price,
        "discount_percentage": discount_percentage,
        "status": "available",
        "source": "mock",
    }


def _validate_response(data, *, source):
    if not isinstance(data, dict):
        raise AIServiceResponseError(
            "The AI pricing service returned an invalid response."
        )

    try:
        current_price = Decimal(str(data["current_price"]))
        discount_percentage = Decimal(str(data["discount_percentage"]))
        response_status = data["status"]
    except (KeyError, InvalidOperation, TypeError, ValueError) as exc:
        raise AIServiceResponseError(
            "The AI pricing service response is missing valid pricing fields."
        ) from exc

    if (
        not current_price.is_finite()
        or current_price < 0
        or not discount_percentage.is_finite()
        or not Decimal("0") <= discount_percentage <= Decimal("100")
        or not isinstance(response_status, str)
        or not response_status.strip()
    ):
        raise AIServiceResponseError(
            "The AI pricing service returned invalid pricing values."
        )

    return {
        "current_price": current_price,
        "discount_percentage": discount_percentage,
        "status": response_status,
        "source": source,
    }