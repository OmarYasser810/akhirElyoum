from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from .models import Merchant


class AccountEndpointTests(TestCase):
    def setUp(self):
        self.password = "StrongTestPassword123!"
        self.user = get_user_model().objects.create_user(
            email="test@example.com",
            phone="+10000000000",
            password=self.password,
            full_name="Test User",
        )

    def test_superuser_uses_staff_flag_without_admin_role(self):
        user = get_user_model().objects.create_superuser(
            email="superuser@example.com",
            phone="+90000000000",
            password=self.password,
            full_name="Test Superuser",
        )

        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.role, get_user_model().Role.CUSTOMER)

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

    def test_merchant_can_view_own_profile(self):
        merchant_user = get_user_model().objects.create_user(
            email="merchant@example.com",
            phone="+30000000000",
            password=self.password,
            full_name="Test Merchant",
            role=get_user_model().Role.MERCHANT,
        )
        merchant = Merchant.objects.create(
            user=merchant_user,
            business_name="Test Business",
            tax_number="TAX-123",
        )
        client = APIClient()
        client.force_authenticate(user=merchant_user)

        response = client.get(reverse("merchant_profile"))

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            body["user"],
            {
                "id": merchant_user.user_id,
                "email": merchant_user.email,
                "full_name": merchant_user.full_name,
                "phone": merchant_user.phone,
                "role": merchant_user.role,
            },
        )
        self.assertEqual(
            {
                key: body["merchant"][key]
                for key in (
                    "id",
                    "business_name",
                    "tax_number",
                    "status",
                    "rejection_reason",
                    "reviewed_at",
                )
            },
            {
                "id": merchant.id,
                "business_name": merchant.business_name,
                "tax_number": merchant.tax_number,
                "status": Merchant.Status.PENDING,
                "rejection_reason": "",
                "reviewed_at": None,
            },
        )
        self.assertTrue(body["merchant"]["created_at"])
        self.assertTrue(body["merchant"]["updated_at"])
        self.assertNotIn("password", body["user"])

    def test_merchant_profile_requires_authentication(self):
        response = APIClient().get(reverse("merchant_profile"))

        self.assertEqual(response.status_code, 401)

    def test_customer_cannot_view_merchant_profile(self):
        client = APIClient()
        client.force_authenticate(user=self.user)

        response = client.get(reverse("merchant_profile"))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json(),
            {"detail": "Merchant access required."},
        )

    def test_merchant_without_profile_gets_not_found(self):
        merchant_user = get_user_model().objects.create_user(
            email="merchant@example.com",
            phone="+30000000000",
            password=self.password,
            full_name="Test Merchant",
            role=get_user_model().Role.MERCHANT,
        )
        client = APIClient()
        client.force_authenticate(user=merchant_user)

        response = client.get(reverse("merchant_profile"))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json(),
            {"detail": "Merchant profile not found."},
        )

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

    def test_merchant_and_staff_can_deactivate_account(self):
        for index, (role, is_staff) in enumerate((
            (get_user_model().Role.MERCHANT, False),
            (get_user_model().Role.CUSTOMER, True),
        )):
            with self.subTest(role=role):
                user = get_user_model().objects.create_user(
                    email=f"{role}@example.com",
                    phone=f"+3000000000{index}",
                    password=self.password,
                    full_name=f"Test {role.title()}",
                    role=role,
                    is_staff=is_staff,
                )
                client = APIClient()
                client.force_authenticate(user=user)

                response = client.delete(
                    reverse("account_deactivate"),
                    {"password": self.password},
                    format="json",
                )

                self.assertEqual(response.status_code, 204)
                user.refresh_from_db()
                self.assertFalse(user.is_active)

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

    def test_merchant_and_staff_can_logout_and_revoke_refresh_tokens(self):
        for index, (role, is_staff) in enumerate((
            (get_user_model().Role.MERCHANT, False),
            (get_user_model().Role.CUSTOMER, True),
        )):
            with self.subTest(role=role):
                user = get_user_model().objects.create_user(
                    email=f"{role}@example.com",
                    phone=f"+4000000000{index}",
                    password=self.password,
                    full_name=f"Test {role.title()}",
                    role=role,
                    is_staff=is_staff,
                )
                client = APIClient()
                client.force_authenticate(user=user)
                refresh = RefreshToken.for_user(user)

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
            full_name="Test Merchant",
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
                "full_name": "Test Merchant",
                "role": "merchant",
                "password": "AnotherStrongPassword123!",
                "password_confirm": "AnotherStrongPassword123!",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        merchant = get_user_model().objects.get(email="merchant@example.com")
        self.assertEqual(merchant.role, get_user_model().Role.MERCHANT)

    def test_registration_requires_nonblank_full_name(self):
        registration_data = {
            "email": "new@example.com",
            "phone": "+20000000000",
            "role": "customer",
            "password": "AnotherStrongPassword123!",
            "password_confirm": "AnotherStrongPassword123!",
        }

        for full_name in (None, "   "):
            with self.subTest(full_name=full_name):
                data = registration_data.copy()
                if full_name is not None:
                    data["full_name"] = full_name

                response = self.client.post(
                    reverse("accounts_register"),
                    data,
                    content_type="application/json",
                )

                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    response.json(),
                    {"detail": "Full name is required."},
                )
                self.assertFalse(
                    get_user_model().objects.filter(
                        email="new@example.com"
                    ).exists()
                )

    def test_user_manager_requires_nonblank_full_name(self):
        with self.assertRaisesMessage(ValueError, "A full name is required."):
            get_user_model().objects.create_user(
                email="no-name@example.com",
                phone="+80000000000",
                password=self.password,
            )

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
                "full_name": "Test Admin",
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
                "full_name": "New User",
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


class MerchantApprovalEndpointTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            email="admin@example.com",
            phone="+60000000000",
            password="StrongTestPassword123!",
            full_name="Test Admin",
            role=user_model.Role.CUSTOMER,
            is_staff=True,
        )
        merchant_user = user_model.objects.create_user(
            email="pending@example.com",
            phone="+70000000000",
            password="StrongTestPassword123!",
            full_name="Pending Merchant",
            role=user_model.Role.MERCHANT,
        )
        self.merchant = Merchant.objects.create(
            user=merchant_user,
            business_name="Pending Bakery",
            tax_number="TAX-PENDING",
            status=Merchant.Status.REJECTED,
            rejection_reason="Needs review",
        )
        self.client = APIClient()

    def test_admin_can_approve_merchant_and_clear_rejection(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            reverse(
                "approve_merchant",
                kwargs={"merchant_id": self.merchant.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant.status, Merchant.Status.APPROVED)
        self.assertEqual(self.merchant.rejection_reason, "")
        self.assertIsNotNone(self.merchant.reviewed_at)

    def test_non_admin_cannot_approve_merchant(self):
        customer = get_user_model().objects.create_user(
            email="customer@example.com",
            phone="+80000000000",
            password="StrongTestPassword123!",
            full_name="Test Customer",
        )
        self.client.force_authenticate(user=customer)

        response = self.client.post(
            reverse(
                "approve_merchant",
                kwargs={"merchant_id": self.merchant.pk},
            )
        )

        self.assertEqual(response.status_code, 403)
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant.status, Merchant.Status.REJECTED)

    def test_approval_returns_not_found_for_unknown_merchant(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            reverse("approve_merchant", kwargs={"merchant_id": 99999})
        )

        self.assertEqual(response.status_code, 404)

    def test_admin_can_list_pending_merchants(self):
        self.merchant.status = Merchant.Status.PENDING
        self.merchant.save(update_fields=["status"])
        self.client.force_authenticate(user=self.admin)

        response = self.client.get(reverse("pending_merchants"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [self.merchant.pk])
