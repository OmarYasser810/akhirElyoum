from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient


class AccountHtmlTests(TestCase):
    def setUp(self):
        self.password = "StrongTestPassword123!"
        self.user = get_user_model().objects.create_user(
            email="test@example.com",
            phone="+10000000000",
            password=self.password,
            full_name="Test User",
        )

    def test_home_page_is_public_and_links_to_auth_pages(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("accounts_login"))
        self.assertContains(response, reverse("accounts_register"))

    def test_register_page_is_available(self):
        response = self.client.get(reverse("accounts_register"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Create account")

    def test_user_can_register_login_and_logout(self):
        response = self.client.post(
            reverse("accounts_register"),
            {
                "email": "new@example.com",
                "phone": "+20000000000",
                "full_name": "New User",
                "role": "buyer",
                "password": "AnotherStrongPassword123!",
                "password_confirm": "AnotherStrongPassword123!",
            },
        )

        self.assertRedirects(response, reverse("accounts_profile"))

        response = self.client.post(reverse("accounts_logout"))
        self.assertRedirects(response, reverse("accounts_login"))

        response = self.client.post(
            reverse("accounts_login"),
            {"email": "test@example.com", "password": self.password},
        )
        self.assertRedirects(response, reverse("accounts_profile"))

        response = self.client.get(reverse("accounts_profile"))
        self.assertContains(response, "Test User")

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
        )

        self.assertRedirects(response, reverse("accounts_profile"))
        merchant = get_user_model().objects.get(email="merchant@example.com")
        self.assertEqual(merchant.role, get_user_model().Role.MERCHANT)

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
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose either Buyer or Merchant.")
        self.assertFalse(
            get_user_model().objects.filter(email="admin@example.com").exists()
        )

    def test_authenticated_user_can_update_profile(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.patch(
            reverse("profile"),
            {"full_name": "Updated User", "phone": "+15550000000"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Updated User")
        self.assertEqual(self.user.phone, "+15550000000")

    def test_user_can_update_profile_from_html_form(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("account_update"),
            {
                "full_name": "Updated User",
                "email": self.user.email,
                "phone": "+15550000000",
            },
        )

        self.assertRedirects(response, reverse("accounts_profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.full_name, "Updated User")
        self.assertEqual(self.user.phone, "+15550000000")

    def test_user_can_deactivate_account_from_html_form(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("account_deactivate_page"),
            {"password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Password is incorrect.")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

        response = self.client.post(
            reverse("account_deactivate_page"),
            {"password": self.password},
        )
        self.assertRedirects(response, reverse("home"))
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_authenticated_user_can_deactivate_account_with_password(self):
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
