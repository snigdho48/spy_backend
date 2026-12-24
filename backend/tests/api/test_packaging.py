import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.infrastructure.models.user import User
from apps.tenants.application.services.workspace_service import SubscriptionService
from apps.tenants.domain.plan_catalog import invalidate_catalog_cache
from apps.tenants.infrastructure.models.catalog import PackageFeature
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
        assert subscribe.data["payment_required"] is True
        SubscriptionService().confirm_pending_payment(
            Tenant.objects.get(pk=monitor["tenant"]["id"])
        )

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

    def test_paid_subscribe_waits_for_payment_confirmation(self, api_client):
        data = _register(api_client, "pay@example.com", "Pay Org")
        _auth(api_client, data["tokens"])
        response = api_client.post(
            reverse("subscription-subscribe"),
            {
                "plan_code": "family",
                "monitored_seats": 2,
                "feature_codes": ["location", "sms"],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["payment_required"] is True
        assert response.data["subscription"]["plan_code"] == "free"
        tenant = Tenant.objects.get(pk=data["tenant"]["id"])
        SubscriptionService().confirm_pending_payment(tenant)
        tenant.refresh_from_db()
        assert tenant.plan == "family"
        assert tenant.monitored_seats == 2
        assert tenant.paid_until is not None

    def test_expired_trial_cannot_restart_free_plan(self, api_client):
        data = _register(api_client, "restart@example.com", "Restart Org")
        tenant = Tenant.objects.get(pk=data["tenant"]["id"])
        tenant.trial_ends_at = timezone.now()
        tenant.save(update_fields=["trial_ends_at", "updated_at"])
        _auth(api_client, data["tokens"])
        response = api_client.post(
            reverse("subscription-subscribe"),
            {"plan_code": "free", "monitored_seats": 1, "feature_codes": []},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_unlisted_feature_cannot_be_quoted(self, api_client):
        data = _register(api_client, "unlist@example.com", "Unlist Org")
        _auth(api_client, data["tokens"])
        feature = PackageFeature.objects.get(code="sms")
        feature.is_active_listing = False
        feature.save(update_fields=["is_active_listing", "updated_at"])
        response = api_client.post(
            reverse("subscription-quote"),
            {
                "plan_code": "personal",
                "monitored_seats": 1,
                "feature_codes": ["sms"],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_expired_trial_blocks_event_list(self, api_client):
        data = _register(api_client, "events-exp@example.com", "Events Exp")
        tenant = Tenant.objects.get(pk=data["tenant"]["id"])
        tenant.trial_ends_at = timezone.now()
        tenant.save(update_fields=["trial_ends_at", "updated_at"])
        _auth(api_client, data["tokens"])
        response = api_client.get(reverse("event-list"))
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        devices = api_client.get(reverse("device-list"))
        assert devices.status_code == status.HTTP_400_BAD_REQUEST
        audit = api_client.get(reverse("audit-list"))
        assert audit.status_code == status.HTTP_400_BAD_REQUEST
        zones = api_client.get(reverse("safe-zone-list"))
        assert zones.status_code == status.HTTP_400_BAD_REQUEST
        keywords = api_client.get(reverse("keyword-list"))
        assert keywords.status_code == status.HTTP_400_BAD_REQUEST

    def test_catalog_cache_avoids_repeat_subscription_queries(self, api_client):
        data = _register(api_client, "cache@example.com", "Cache Org")
        tenant = Tenant.objects.get(pk=data["tenant"]["id"])
        invalidate_catalog_cache()
        service = SubscriptionService()
        with CaptureQueriesContext(connection) as first:
            service.get_tenant_subscription(tenant)
        with CaptureQueriesContext(connection) as second:
            service.get_tenant_subscription(tenant)
        assert len(first) > len(second)
        assert len(second) <= 2

    def test_invite_member_respects_package_member_cap(self, api_client):
        owner = _register(api_client, "owner-mem@example.com", "Member Org")
        extra = User.objects.create_user(
            email="extra-mem@example.com",
            password="SecurePass123!",
            full_name="Extra",
        )
        third = User.objects.create_user(
            email="third-mem@example.com",
            password="SecurePass123!",
            full_name="Third",
        )
        _auth(api_client, owner["tokens"])
        first = api_client.post(
            reverse("workspace-members"),
            {"email": extra.email, "role": "monitor"},
            format="json",
        )
        assert first.status_code == status.HTTP_201_CREATED
        second = api_client.post(
            reverse("workspace-members"),
            {"email": third.email, "role": "viewer"},
            format="json",
        )
        assert second.status_code == status.HTTP_400_BAD_REQUEST

    def test_expired_paid_period_creates_renewal_payment(self, api_client):
        data = _register(api_client, "renew@example.com", "Renew Org")
        tenant = Tenant.objects.get(pk=data["tenant"]["id"])
        SubscriptionService().subscribe(
            tenant=tenant,
            plan_code="personal",
            monitored_seats=1,
            feature_codes=["location"],
            require_payment=False,
        )
        tenant.refresh_from_db()
        tenant.paid_until = timezone.now()
        tenant.save(update_fields=["paid_until", "updated_at"])
        _auth(api_client, data["tokens"])
        current = api_client.get(reverse("subscription-current"))
        assert current.status_code == status.HTTP_200_OK
        assert current.data["subscription"]["paid_expired"] is True
        assert current.data["subscription"]["payment_required"] is True
        assert current.data["subscription"]["pending_payment"]["plan_code"] == "personal"
