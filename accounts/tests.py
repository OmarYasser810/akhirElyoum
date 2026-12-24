from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from .admin import AccountCreationForm
from .models import Merchant


class AccountEndpointTests(TestCase):
    def setUp(self):
        cache.clear()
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

    def test_rejected_merchant_can_edit_and_resubmit_profile(self):
        merchant_user = get_user_model().objects.create_user(
            email="merchant@example.com",
            phone="+30000000000",
            password=self.password,
            full_name="Test Merchant",
            role=get_user_model().Role.MERCHANT,
        )
        merchant = Merchant.objects.create(
            user=merchant_user,
            business_name="Rejected Business",
            tax_number="TAX-REJECTED",
            status=Merchant.Status.REJECTED,
            rejection_reason="Update your business details.",
            reviewed_at=timezone.now(),
        )
        client = APIClient()
        client.force_authenticate(user=merchant_user)

        response = client.patch(
            reverse("merchant_profile"),
            {"business_name": "Updated Business"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        merchant.refresh_from_db()
        self.assertEqual(merchant.business_name, "Updated Business")
        self.assertEqual(merchant.status, Merchant.Status.PENDING)
        self.assertEqual(merchant.rejection_reason, "")
        self.assertIsNone(merchant.reviewed_at)

    def test_approved_merchant_cannot_edit_profile_directly(self):
        merchant_user = get_user_model().objects.create_user(
            email="merchant@example.com",
            phone="+30000000000",
            password=self.password,
            full_name="Test Merchant",
            role=get_user_model().Role.MERCHANT,
        )
        Merchant.objects.create(
            user=merchant_user,
            business_name="Approved Business",
            tax_number="TAX-APPROVED",
            status=Merchant.Status.APPROVED,
        )
        client = APIClient()
        client.force_authenticate(user=merchant_user)

        response = client.patch(
            reverse("merchant_profile"),
            {"business_name": "Changed Business"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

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
                self.assertEqual(user.deactivation_reason, "User-initiated account deactivation.")
                self.assertEqual(user.deactivated_by, user)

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
                "business_name": "Test Business",
                "tax_number": "TAX-REGISTRATION-1",
                "password": "AnotherStrongPassword123!",
                "password_confirm": "AnotherStrongPassword123!",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        merchant = get_user_model().objects.get(email="merchant@example.com")
        self.assertEqual(merchant.role, get_user_model().Role.MERCHANT)
        self.assertEqual(merchant.merchant_profile.business_name, "Test Business")
        self.assertEqual(merchant.merchant_profile.tax_number, "TAX-REGISTRATION-1")
        self.assertEqual(
            merchant.merchant_profile.status,
            Merchant.Status.PENDING,
        )
        admin = get_user_model().objects.create_user(
            email="admin@example.com",
            phone="+90000000000",
            password="AnotherStrongPassword123!",
            full_name="Test Admin",
            is_staff=True,
        )
        admin_client = APIClient()
        admin_client.force_authenticate(user=admin)
        pending_response = admin_client.get(reverse("pending_merchants"))

        self.assertEqual(pending_response.status_code, 200)
        self.assertEqual(
            [item["id"] for item in pending_response.data],
            [merchant.merchant_profile.pk],
        )

    def test_merchant_registration_requires_profile_details(self):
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

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            get_user_model().objects.filter(email="merchant@example.com").exists()
        )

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

    def test_admin_can_reject_pending_merchant_with_reason(self):
        self.merchant.status = Merchant.Status.PENDING
        self.merchant.rejection_reason = ""
        self.merchant.save(update_fields=("status", "rejection_reason"))
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            reverse(
                "reject_merchant",
                kwargs={"merchant_id": self.merchant.pk},
            ),
            {"reason": "Please update your business details."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant.status, Merchant.Status.REJECTED)
        self.assertEqual(
            self.merchant.rejection_reason,
            "Please update your business details.",
        )
        self.assertIsNotNone(self.merchant.reviewed_at)

    def test_admin_cannot_reject_without_a_reason(self):
        self.merchant.status = Merchant.Status.PENDING
        self.merchant.save(update_fields=("status",))
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            reverse(
                "reject_merchant",
                kwargs={"merchant_id": self.merchant.pk},
            ),
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant.status, Merchant.Status.PENDING)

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
        self.assertEqual(response.data[0]["user"]["id"], self.merchant.user_id)

    def test_non_admin_cannot_reject_merchant(self):
        customer = get_user_model().objects.create_user(
            email="customer@example.com",
            phone="+80000000000",
            password="StrongTestPassword123!",
            full_name="Test Customer",
        )
        self.merchant.status = Merchant.Status.PENDING
        self.merchant.save(update_fields=("status",))
        self.client.force_authenticate(user=customer)

        response = self.client.post(
            reverse(
                "reject_merchant",
                kwargs={"merchant_id": self.merchant.pk},
            ),
            {"reason": "Not an admin."},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant.status, Merchant.Status.PENDING)

    def test_superuser_without_staff_flag_can_approve_merchant(self):
        superuser = get_user_model().objects.create_user(
            email="superuser@example.com",
            phone="+90000000000",
            password="StrongTestPassword123!",
            full_name="Test Superuser",
            is_superuser=True,
        )
        self.client.force_authenticate(user=superuser)

        response = self.client.post(
            reverse(
                "approve_merchant",
                kwargs={"merchant_id": self.merchant.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant.status, Merchant.Status.APPROVED)


class AdminUserManagementEndpointTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            email="admin@example.com",
            phone="+10000000001",
            password="StrongTestPassword123!",
            full_name="Test Admin",
            is_staff=True,
        )
        self.customer = user_model.objects.create_user(
            email="customer@example.com",
            phone="+10000000002",
            password="StrongTestPassword123!",
            full_name="Test Customer",
        )
        self.merchant_user = user_model.objects.create_user(
            email="merchant@example.com",
            phone="+10000000003",
            password="StrongTestPassword123!",
            full_name="Test Merchant",
            role=user_model.Role.MERCHANT,
        )
        self.merchant = Merchant.objects.create(
            user=self.merchant_user,
            business_name="Test Business",
            tax_number="TAX-ADMIN-1",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_admin_can_list_all_users_and_filter_by_role(self):
        all_response = self.client.get(reverse("admin_users"))
        merchant_response = self.client.get(
            reverse("admin_users"),
            {"role": "merchant"},
        )

        self.assertEqual(all_response.status_code, 200)
        self.assertEqual(len(all_response.data), 3)
        self.assertEqual(merchant_response.status_code, 200)
        self.assertEqual(
            [user["role"] for user in merchant_response.data],
            ["merchant"],
        )
        self.assertEqual(
            merchant_response.data[0]["merchant"]["business_name"],
            "Test Business",
        )
        self.assertIsNone(all_response.data[0]["merchant"])

    def test_admin_user_list_rejects_unknown_roles(self):
        response = self.client.get(reverse("admin_users"), {"role": "admin"})

        self.assertEqual(response.status_code, 400)

    def test_admin_can_update_customer_and_merchant_accounts(self):
        customer_response = self.client.patch(
            reverse("admin_update_user", kwargs={"user_id": self.customer.pk}),
            {"full_name": "Updated Customer", "phone": "+10000000004"},
            format="json",
        )
        merchant_response = self.client.patch(
            reverse(
                "admin_update_user",
                kwargs={"user_id": self.merchant_user.pk},
            ),
            {
                "email": "updated-merchant@example.com",
                "business_name": "Updated Business",
                "tax_number": "TAX-ADMIN-2",
            },
            format="json",
        )

        self.assertEqual(customer_response.status_code, 200)
        self.assertEqual(
            customer_response.data["full_name"],
            "Updated Customer",
        )
        self.assertEqual(merchant_response.status_code, 200)
        self.assertEqual(
            merchant_response.data["merchant"]["business_name"],
            "Updated Business",
        )
        self.merchant_user.refresh_from_db()
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant_user.email, "updated-merchant@example.com")
        self.assertEqual(self.merchant.tax_number, "TAX-ADMIN-2")

    def test_admin_cannot_change_user_role(self):
        response = self.client.patch(
            reverse("admin_update_user", kwargs={"user_id": self.customer.pk}),
            {"role": "merchant"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.role, get_user_model().Role.CUSTOMER)

    def test_admin_cannot_assign_duplicate_merchant_tax_number(self):
        other_merchant_user = get_user_model().objects.create_user(
            email="other-merchant@example.com",
            phone="+10000000005",
            password="StrongTestPassword123!",
            full_name="Other Merchant",
            role=get_user_model().Role.MERCHANT,
        )
        other_merchant = Merchant.objects.create(
            user=other_merchant_user,
            business_name="Other Business",
            tax_number="TAX-ADMIN-3",
        )

        response = self.client.patch(
            reverse(
                "admin_update_user",
                kwargs={"user_id": self.merchant_user.pk},
            ),
            {"tax_number": other_merchant.tax_number},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.merchant.refresh_from_db()
        self.assertEqual(self.merchant.tax_number, "TAX-ADMIN-1")

    def test_admin_can_deactivate_customer_or_merchant(self):
        for user in (self.customer, self.merchant_user):
            with self.subTest(user=user.email):
                response = self.client.post(
                    reverse(
                        "admin_deactivate_user",
                        kwargs={"user_id": user.pk},
                    ),
                    {"reason": "Policy violation."},
                    format="json",
                )

                self.assertEqual(response.status_code, 204)
                user.refresh_from_db()
                self.assertFalse(user.is_active)
                self.assertEqual(user.deactivation_reason, "Policy violation.")
                self.assertEqual(user.deactivated_by, self.admin)

    def test_admin_deactivation_requires_a_reason(self):
        response = self.client.post(
            reverse(
                "admin_deactivate_user",
                kwargs={"user_id": self.customer.pk},
            ),
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

    def test_staff_cannot_deactivate_staff_or_themselves(self):
        other_staff = get_user_model().objects.create_user(
            email="other-staff@example.com",
            phone="+10000000006",
            password="StrongTestPassword123!",
            full_name="Other Staff",
            is_staff=True,
        )

        for user in (self.admin, other_staff):
            with self.subTest(user=user.email):
                response = self.client.post(
                    reverse(
                        "admin_deactivate_user",
                        kwargs={"user_id": user.pk},
                    ),
                    {"reason": "No longer needed."},
                    format="json",
                )

                self.assertEqual(response.status_code, 403)
                user.refresh_from_db()
                self.assertTrue(user.is_active)

    def test_superuser_can_deactivate_staff_account(self):
        superuser = get_user_model().objects.create_superuser(
            email="superuser@example.com",
            phone="+10000000007",
            password="StrongTestPassword123!",
            full_name="Test Superuser",
        )
        self.client.force_authenticate(user=superuser)

        response = self.client.post(
            reverse(
                "admin_deactivate_user",
                kwargs={"user_id": self.admin.pk},
            ),
            {"reason": "Security review."},
            format="json",
        )

        self.assertEqual(response.status_code, 204)
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_active)
        self.assertEqual(self.admin.deactivated_by, superuser)

    def test_non_admin_cannot_manage_users(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(reverse("admin_users"))

        self.assertEqual(response.status_code, 403)


class AccountThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    @patch(
        "rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES",
        {"account_register": "1/hour"},
    )
    def test_registration_is_rate_limited(self):
        registration_data = {
            "email": "new@example.com",
            "phone": "+10000000008",
            "full_name": "New User",
            "role": "customer",
            "password": "AnotherStrongPassword123!",
            "password_confirm": "AnotherStrongPassword123!",
        }

        first_response = self.client.post(
            reverse("accounts_register"),
            registration_data,
            format="json",
        )
        second_response = self.client.post(
            reverse("accounts_register"),
            registration_data,
            format="json",
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 429)

    @patch(
        "rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES",
        {"account_login": "1/minute"},
    )
    def test_login_is_rate_limited(self):
        user = get_user_model().objects.create_user(
            email="login@example.com",
            phone="+10000000009",
            password="StrongTestPassword123!",
            full_name="Login User",
        )
        login_data = {
            "email": user.email,
            "password": "StrongTestPassword123!",
        }

        first_response = self.client.post(
            reverse("accounts_login"),
            login_data,
            format="json",
        )
        second_response = self.client.post(
            reverse("accounts_login"),
            login_data,
            format="json",
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 429)


class AccountAdminTests(TestCase):
    def test_user_and_merchant_are_registered_in_django_admin(self):
        self.assertIn(get_user_model(), admin.site._registry)
        self.assertIn(Merchant, admin.site._registry)

    def test_admin_user_creation_form_hashes_password(self):
        form = AccountCreationForm(
            data={
                "email": "admin-created@example.com",
                "phone": "+10000000010",
                "full_name": "Admin Created",
                "role": get_user_model().Role.CUSTOMER,
                "password1": "AnotherStrongPassword123!",
                "password2": "AnotherStrongPassword123!",
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertTrue(user.check_password("AnotherStrongPassword123!"))
