from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken


class AccountEndpointTests(TestCase):
    def setUp(self):
        self.password = "StrongTestPassword123!"
        self.user = get_user_model().objects.create_user(
            email="test@example.com",
            phone="+10000000000",
            password=self.password,
            full_name="Test User",
        )

    def test_registration_only_accepts_post(self):
        response = self.client.get(reverse("accounts_register"))

        self.assertEqual(response.status_code, 405)

    def test_user_can_logout(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts_logout"))
        self.assertRedirects(
            response,
            reverse("accounts_login"),
            fetch_redirect_response=False,
        )

    def test_login_returns_jwt_tokens_and_user_details(self):
        response = self.client.post(
            reverse("accounts_login"),
            {"email": " TEST@example.com ", "password": self.password},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.json())
        self.assertIn("refresh", response.json())
        self.assertEqual(
            response.json()["user"],
            {
                "id": self.user.user_id,
                "email": self.user.email,
                "full_name": self.user.full_name,
                "role": self.user.role,
            },
        )

    def test_login_rejects_invalid_credentials(self):
        response = self.client.post(
            reverse("accounts_login"),
            {"email": self.user.email, "password": "wrong-password"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"detail": "Invalid email or password."})

    def test_customer_can_view_own_profile(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.get(reverse("customer_profile"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "user": {
                    "id": self.user.user_id,
                    "email": self.user.email,
                    "full_name": self.user.full_name,
                    "phone": self.user.phone,
                    "role": self.user.role,
                },
            },
        )
        self.assertNotIn("password", response.json()["user"])

    def test_customer_can_update_own_profile(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.patch(
            reverse("account_update"),
            {"full_name": "Updated Customer", "phone": "+15550000000"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["full_name"], "Updated Customer")
        self.assertEqual(response.json()["user"]["phone"], "+15550000000")
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Updated Customer")
        self.assertEqual(self.user.phone, "+15550000000")

    def test_customer_cannot_change_role_through_profile_update(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.patch(
            reverse("account_update"),
            {"role": "admin"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, get_user_model().Role.CUSTOMER)

    def test_account_update_api_requires_authentication(self):
        response = APIClient().patch(
            reverse("account_update"),
            {"full_name": "Updated Customer"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_customer_profile_requires_authentication(self):
        response = APIClient().get(reverse("customer_profile"))

        self.assertEqual(response.status_code, 401)

    def test_customer_can_deactivate_account_with_password(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.delete(
            reverse("account_deactivate"),
            {"password": self.password},
            format="json",
        )

        self.assertEqual(response.status_code, 204)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_customer_cannot_deactivate_account_with_wrong_password(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.delete(
            reverse("account_deactivate"),
            {"password": "wrong-password"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "Password is incorrect."})
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_customer_can_logout_and_revoke_refresh_token(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        refresh = RefreshToken.for_user(self.user)

        response = client.post(
            reverse("accounts_logout"),
            {"refresh": str(refresh)},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"detail": "Logged out successfully."},
        )
        with self.assertRaises(TokenError):
            RefreshToken(str(refresh))

    def test_non_customer_cannot_view_customer_profile(self):
        merchant = get_user_model().objects.create_user(
            email="merchant@example.com",
            phone="+30000000000",
            password=self.password,
            role=get_user_model().Role.MERCHANT,
        )
        client = APIClient()
        client.force_authenticate(user=merchant)

        response = client.get(reverse("customer_profile"))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "Customer access required."})

    def test_registration_saves_selected_merchant_role(self):
        response = self.client.post(
            reverse("accounts_register"),
            {
                "email": "merchant@example.com",
                "phone": "+30000000000",
                "role": "merchant",
                "password": "AnotherStrongPassword123!",
                "password_confirm": "AnotherStrongPassword123!",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        merchant = get_user_model().objects.get(email="merchant@example.com")
        self.assertEqual(merchant.role, get_user_model().Role.MERCHANT)

    def test_registration_returns_tokens_and_user_details(self):
        response = self.client.post(
            reverse("accounts_register"),
            {
                "email": " new@example.com ",
                "phone": " +20000000000 ",
                "full_name": "New User",
                "role": "customer",
                "password": "AnotherStrongPassword123!",
                "password_confirm": "AnotherStrongPassword123!",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertIn("access", body)
        self.assertIn("refresh", body)
        self.assertEqual(
            body["user"],
            {
                "id": get_user_model().objects.get(email="new@example.com").user_id,
                "email": "new@example.com",
                "full_name": "New User",
                "role": "customer",
            },
        )

    def test_registration_rejects_admin_role(self):
        response = self.client.post(
            reverse("accounts_register"),
            {
                "email": "admin@example.com",
                "phone": "+40000000000",
                "role": "admin",
                "password": "AnotherStrongPassword123!",
                "password_confirm": "AnotherStrongPassword123!",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"detail": "Choose either Customer or Merchant."},
        )
        self.assertFalse(
            get_user_model().objects.filter(email="admin@example.com").exists()
        )

    def test_registration_rejects_duplicate_email_or_phone(self):
        response = self.client.post(
            reverse("accounts_register"),
            {
                "email": "new@example.com",
                "phone": self.user.phone,
                "role": "customer",
                "password": "AnotherStrongPassword123!",
                "password_confirm": "AnotherStrongPassword123!",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json(),
            {"detail": "An account with this email or phone already exists."},
        )
        self.assertFalse(
            get_user_model().objects.filter(email="new@example.com").exists()
        )
