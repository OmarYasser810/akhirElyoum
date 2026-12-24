# Akhir El-Yom

Akhir El-Yom is a Django REST Framework backend for a marketplace that helps merchants sell products approaching their expiration date at dynamically discounted prices. It provides customer and merchant accounts, merchant application review, product inventory management, and AI-assisted pricing.

## Features

- Customer and merchant registration with email-based login
- JWT access and refresh tokens
- Customer and merchant profile management
- Merchant applications with pending, approved, and rejected states
- Staff endpoints for reviewing merchants and managing users
- Product and inventory management for approved merchants
- Dynamic product pricing using a mock implementation or an external pricing service
- PostgreSQL persistence

## Technology

- Python 3.12+
- Django 6.1
- Django REST Framework
- Simple JWT
- PostgreSQL and psycopg
- python-dotenv

## Getting Started (Windows)

### Prerequisites

- Python 3.12 or later
- PostgreSQL, with a database created for the application

### 1. Create and activate a virtual environment

From the repository root, run:

```powershell
python -m venv env
.\env\Scripts\Activate.ps1
```

If PowerShell does not allow script activation, use Command Prompt:

```cmd
env\Scripts\activate.bat
```

### 2. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example configuration:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and replace the example database password and signing keys. Generate random keys with this command, running it separately for `DJANGO_SECRET_KEY` and `JWT_SIGNING_KEY`:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

The settings read these variables from `.env`:

| Variable | Required | Default | Description |
|---|---:|---|---|
| `DJANGO_SECRET_KEY` | Yes | — | Django secret key |
| `JWT_SIGNING_KEY` | Yes | — | Key used to sign JWTs |
| `DJANGO_DEBUG` | No | `true` | Enables Django debug mode when set to `true`, `1`, `yes`, or `on` |
| `ALLOWED_HOSTS` | No | `localhost,127.0.0.1` | Comma-separated allowed host names |
| `DB_NAME` | No | `akhirElyoum` | PostgreSQL database name |
| `DB_USER` | Yes | — | PostgreSQL username |
| `DB_PASSWORD` | Yes | — | PostgreSQL password |
| `DB_HOST` | No | `localhost` | PostgreSQL host |
| `DB_PORT` | No | `5432` | PostgreSQL port |
| `USE_MOCK_AI` | No | `true` | Uses the built-in mock pricing calculation when true |
| `AI_BASE_URL` | No | `http://127.0.0.1:8001` | Base URL of the external pricing service when mock mode is disabled |

`.env` and the local virtual environment are excluded from Git. Do not commit real credentials or use development settings in production.

### 4. Apply migrations and create a staff account

Ensure PostgreSQL is running and the database configured in `.env` exists, then run:

```powershell
python manage.py migrate
python manage.py createsuperuser
```

The custom user model uses email, phone number, and full name. The superuser command will prompt for the required account information.

### 5. Start the server

```powershell
python manage.py runserver
```

The API will be available at `http://127.0.0.1:8000/`. Django admin is at `http://127.0.0.1:8000/admin/`.

## API

Unless noted otherwise, endpoints require a valid JWT access token:

```http
Authorization: Bearer <access-token>
```

### Authentication

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `POST` | `/api/accounts/register/` | Public | Register a customer or merchant |
| `POST` | `/api/accounts/login/` | Public | Log in with email and password |
| `POST` | `/api/token/` | Public | Obtain a Simple JWT token pair |
| `POST` | `/api/token/refresh/` | Public | Refresh an access token |
| `POST` | `/api/accounts/logout/` | Authenticated | Blacklist the supplied refresh token |

Merchant registration requires `business_name` and `tax_number` in addition to the normal account fields. New merchant applications start in the pending state.

### Profiles and accounts

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `GET`, `PATCH` | `/api/accounts/customer/profile/` | Customer | Read or update the customer profile |
| `PATCH` | `/api/accounts/customer/update/` | Customer | Update the customer profile |
| `GET`, `PATCH` | `/api/accounts/merchant/profile/` | Merchant | Read or update a merchant profile |
| `DELETE` | `/api/accounts/deactivate/` | Authenticated | Deactivate the current account |

Approved merchant profiles cannot be changed through the merchant profile endpoint. Rejected merchants can update their details to resubmit for review.

### Staff account and merchant review

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/accounts/admin/users/` | List users; optionally filter with `?role=customer` or `?role=merchant` |
| `PATCH` | `/api/accounts/admin/users/<user_id>/` | Update a user or merchant profile |
| `POST` | `/api/accounts/admin/users/<user_id>/deactivate/` | Deactivate a user |
| `GET` | `/api/accounts/admin/merchants/pending/` | List pending merchant applications |
| `POST` | `/api/accounts/admin/merchants/<merchant_id>/approve/` | Approve a merchant |
| `POST` | `/api/accounts/admin/merchants/<merchant_id>/reject/` | Reject a merchant |

These endpoints require an authenticated staff or superuser account. Rejection requests include a `reason`.

### Products and pricing

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `GET` | `/api/products/` | Public | List in-stock, unexpired products |
| `GET` | `/api/products/<item_id>/` | Public | View an in-stock, unexpired product |
| `POST` | `/api/products/` | Approved merchant | Create a product |
| `PUT`, `PATCH`, `DELETE` | `/api/products/<item_id>/` | Product-owning approved merchant | Replace, update, or delete a product |
| `GET` | `/api/products/merchant/inventory/` | Merchant | List the current merchant's products |
| `POST` | `/api/products/pricing/calculate/` | Authenticated | Calculate a product's price |

Product creation requires `category`, `title`, `cost_price`, `base_price`, `qty_available`, and `expires_at`. `cost_price` must be non-negative, `base_price` must be positive, and neither the base nor current price can fall below the cost. Cost is only returned in merchant inventory and management responses. Existing products may have no cost recorded until the merchant sets it. New products require `qty_available` of at least 1; `quantity` and `demand_score` are optional, and quantities cannot be negative. The category must already exist. The current price is initialized to the base price, and demand is returned as a derived `none`, `low`, `medium`, or `high` label.

The product catalog accepts optional `category` (category ID), `search` (title text), `min_price`, and `max_price` query parameters. Use `ordering=expires_at`, `-expires_at`, `current_price`, or `-current_price` to order by expiry or current price. Prices are filtered against `current_price`.

The pricing endpoint accepts `product_id`, `min_discount`, `max_discount`, and `demand_score`. Discount values and demand score are decimals from `0` to `1`; `min_discount` must not exceed `max_discount`. Discounts that would reduce the price below the merchant's cost are rejected. Expired products cannot be priced. When `USE_MOCK_AI=false`, the application sends a request to `<AI_BASE_URL>/pricing/calculate`.

### Orders

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `POST` | `/api/orders/` | Customer | Create an order and reserve stock |
| `GET` | `/api/orders/` | Customer | List the current customer's orders |
| `GET` | `/api/orders/<order_id>/` | Owning customer | View an order and its items |
| `POST` | `/api/orders/<order_id>/cancel/` | Owning customer | Cancel pending items and restore stock |
| `GET` | `/api/orders/merchant/items/` | Merchant | View only the merchant's order items |
| `PATCH` | `/api/orders/items/<order_item_id>/status/` | Approved owning merchant | Update an item's fulfillment status |

Create orders with `{"items": [{"product_id": 1, "quantity": 2}]}`. The server checks stock and expiration, reserves stock transactionally, and calculates line and order totals using current product prices. Orders may contain products from multiple merchants. Merchants update only their own items: `pending` can become `confirmed` or `cancelled`; `confirmed` can become `completed` or `cancelled`. Customers may cancel only while no item has been confirmed or completed. Cancelled items restore stock once. The order status summarizes the item statuses.

### Example: register a customer

```powershell
$body = @{
  email = "customer@example.com"
  phone = "+201000000000"
  full_name = "Example Customer"
  role = "customer"
  password = "Use-A-Strong-Password-123!"
  password_confirm = "Use-A-Strong-Password-123!"
} | ConvertTo-Json

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/accounts/register/" `
  -ContentType "application/json" `
  -Body $body
```

The response includes access and refresh tokens plus the new user's public profile. Use the access token as a Bearer token for protected endpoints.

## Tests

Run the Django test suite with the project environment activated and PostgreSQL configured:

```powershell
python manage.py test
```

Run an individual app's tests with:

```powershell
python manage.py test accounts
python manage.py test products
```

## Security and Deployment

- Keep `.env` out of version control and use unique, secret key values for each deployment.
- Set `DJANGO_DEBUG=false` in production.
- Configure `ALLOWED_HOSTS`, CORS origins, database access, and HTTPS for the deployment environment.
- Access tokens expire after 10 minutes; refresh tokens expire after one day.
- Registration and login endpoints are rate limited.