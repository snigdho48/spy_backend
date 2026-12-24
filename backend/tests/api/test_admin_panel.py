import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.infrastructure.models.user import User
from apps.tenants.infrastructure.models.catalog import PackagePlan


@pytest.fixture
def api_client():
    return APIClient()


def _register(api_client, email, tenant_name):
    response = api_client.post(
        reverse("auth-register"),
        {
            "email": email,
            "password": "SecurePass123!",
            "full_name": email.split("@")[0],
            "tenant_name": tenant_name,
        },
        format="json",
    )
    assert response.status_code == status.HTTP_201_CREATED
    return response.data


def _auth(api_client, tokens):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")


def _staff_user():
    return User.objects.create_superuser(
        email="staff@example.com",
        password="SecurePass123!",
        full_name="Staff",
    )


@pytest.mark.django_db
class TestAdminPanelApi:
    def test_non_staff_cannot_open_admin_overview(self, api_client):
        data = _register(api_client, "member@example.com", "Member Org")
        _auth(api_client, data["tokens"])
        response = api_client.get(reverse("admin-overview"))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_can_list_users_packages_and_update_price(self, api_client):
        staff = _staff_user()
        login = api_client.post(
            reverse("auth-login"),
            {"email": staff.email, "password": "SecurePass123!"},
            format="json",
        )
        assert login.status_code == status.HTTP_200_OK
        _auth(api_client, login.data)

        overview = api_client.get(reverse("admin-overview"))
        assert overview.status_code == status.HTTP_200_OK
        assert overview.data["packages"] >= 4

        packages = api_client.get(reverse("admin-packages"))
        assert packages.status_code == status.HTTP_200_OK
        assert {row["code"] for row in packages.data["results"]} >= {
            "free",
            "personal",
            "family",
            "distributor",
        }

        patched = api_client.patch(
            reverse("admin-package-detail", kwargs={"code": "personal"}),
            {"price_per_user_usd": "5.49"},
            format="json",
        )
        assert patched.status_code == status.HTTP_200_OK
        assert float(patched.data["package"]["price_per_user_usd"]) == 5.49
        assert float(PackagePlan.objects.get(code="personal").price_per_user_usd) == 5.49

        public_plans = api_client.get(reverse("subscription-plans"))
        personal = next(p for p in public_plans.data["plans"] if p["code"] == "personal")
        assert personal["price_per_user_usd"] == 5.49
