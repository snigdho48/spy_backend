import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.tenants.infrastructure.models.tenant import Tenant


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


@pytest.mark.django_db
class TestPackaging:
    def test_new_workspace_starts_on_thirty_day_free_trial(self, api_client):
        data = _register(api_client, "trial@example.com", "Trial Org")
        sub = data["subscription"]
        assert sub["plan_code"] == "free"
        assert sub["max_devices"] == 1
        assert sub["monitored_seats"] == 1
        assert sub["price_monthly_usd"] == 0
        assert sub["trial_expired"] is False
        assert sub["trial_ends_at"]

    def test_quote_multiplies_package_and_features_by_user_count(self, api_client):
        data = _register(api_client, "quote@example.com", "Quote Org")
        _auth(api_client, data["tokens"])
        response = api_client.post(
            reverse("subscription-quote"),
            {
                "plan_code": "family",
                "monitored_seats": 3,
                "feature_codes": ["location", "sms"],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        quote = response.data["quote"]
        # family 3.49 + location 1.00 + sms 0.75 = 5.24; * 3 users = 15.72
        assert quote["unit_price_usd"] == 5.24
        assert quote["price_monthly_usd"] == 15.72
        assert quote["monitored_seats"] == 3

    def test_paid_subscribe_requires_features(self, api_client):
        data = _register(api_client, "needfeat@example.com", "Need Feat")
        _auth(api_client, data["tokens"])
        response = api_client.post(
            reverse("subscription-subscribe"),
            {"plan_code": "personal", "monitored_seats": 1, "feature_codes": []},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_pairing_rejects_feature_not_in_package(self, api_client):
        monitored = _register(api_client, "kid-pack@example.com", "Kid Pack")
        monitor = _register(api_client, "parent-pack@example.com", "Parent Pack")
        _auth(api_client, monitor["tokens"])
        subscribe = api_client.post(
            reverse("subscription-subscribe"),
            {
                "plan_code": "personal",
                "monitored_seats": 1,
                "feature_codes": ["location"],
            },
            format="json",
        )
        assert subscribe.status_code == status.HTTP_200_OK

        _auth(api_client, monitored["tokens"])
        initiate = api_client.post(
            reverse("device-pair-initiate"),
            {
                "device_name": "Kid Phone",
                "platform": "android",
                "device_fingerprint": "fp-pack-1",
            },
            format="json",
        )
        _auth(api_client, monitor["tokens"])
        complete = api_client.post(
            reverse("device-pair-complete"),
            {
                "pairing_code": initiate.data["pairing_code"],
                "consent_scopes": ["location", "sms"],
                "consent_version": "1.0.0",
            },
            format="json",
        )
        assert complete.status_code == status.HTTP_400_BAD_REQUEST

    def test_expired_free_trial_blocks_pairing(self, api_client):
        monitored = _register(api_client, "kid-exp@example.com", "Kid Exp")
        monitor = _register(api_client, "parent-exp@example.com", "Parent Exp")
        tenant = Tenant.objects.get(pk=monitor["tenant"]["id"])
        tenant.trial_ends_at = timezone.now()
        tenant.save(update_fields=["trial_ends_at", "updated_at"])

        _auth(api_client, monitored["tokens"])
        initiate = api_client.post(
            reverse("device-pair-initiate"),
            {
                "device_name": "Kid Phone",
                "platform": "android",
                "device_fingerprint": "fp-exp-1",
            },
            format="json",
        )
        _auth(api_client, monitor["tokens"])
        complete = api_client.post(
            reverse("device-pair-complete"),
            {
                "pairing_code": initiate.data["pairing_code"],
                "consent_scopes": ["location"],
                "consent_version": "1.0.0",
            },
            format="json",
        )
        assert complete.status_code == status.HTTP_400_BAD_REQUEST
