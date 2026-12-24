import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.devices.infrastructure.models.device import Device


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
class TestCrossAccountPairing:
    def test_monitored_device_can_initiate_pairing(self, api_client):
        monitored_data = _register(api_client, "monitored@example.com", "Monitored Org")
        _auth(api_client, monitored_data["tokens"])

        initiate = api_client.post(
            reverse("device-pair-initiate"),
            {
                "device_name": "Kid Phone",
                "platform": "android",
                "device_fingerprint": "fp-monitored-1",
            },
            format="json",
        )
        assert initiate.status_code == status.HTTP_201_CREATED
        assert initiate.data["pairing_code"]

    def test_approver_completes_pairing_from_different_account(self, api_client):
        monitored_data = _register(api_client, "kid@example.com", "Kid Personal")
        monitor_data = _register(api_client, "parent@example.com", "Family Monitor")

        _auth(api_client, monitored_data["tokens"])
        initiate = api_client.post(
            reverse("device-pair-initiate"),
            {
                "device_name": "Kid Phone",
                "platform": "android",
                "device_fingerprint": "fp-cross-1",
            },
            format="json",
        )
        pairing_code = initiate.data["pairing_code"]

        _auth(api_client, monitor_data["tokens"])
        complete = api_client.post(
            reverse("device-pair-complete"),
            {
                "pairing_code": pairing_code.replace("-", ""),
                "consent_scopes": ["location", "battery"],
                "consent_version": "1.0.0",
            },
            format="json",
        )
        assert complete.status_code == status.HTTP_201_CREATED

        devices = api_client.get(reverse("device-list"), format="json")
        assert devices.status_code == status.HTTP_200_OK
        assert devices.data["count"] == 1
        assert devices.data["results"][0]["name"] == "Kid Phone"

        device = Device.objects.get(name="Kid Phone")
        assert str(device.tenant_id) == str(monitor_data["tenant"]["id"])

    def test_repair_after_disconnect_reuses_fingerprint(self, api_client):
        monitored = _register(api_client, "repair-kid@example.com", "Kid Repair")
        monitor = _register(api_client, "repair-parent@example.com", "Family Repair")

        _auth(api_client, monitored["tokens"])
        first = api_client.post(
            reverse("device-pair-initiate"),
            {
                "device_name": "Kid Phone",
                "platform": "android",
                "device_fingerprint": "fp-repair-1",
            },
            format="json",
        )
        _auth(api_client, monitor["tokens"])
        complete = api_client.post(
            reverse("device-pair-complete"),
            {
                "pairing_code": first.data["pairing_code"],
                "consent_scopes": ["location"],
                "consent_version": "1.0.0",
            },
            format="json",
        )
        assert complete.status_code == status.HTTP_201_CREATED
        device_id = complete.data["device"]["id"]

        disconnect = api_client.post(
            reverse("device-disconnect", kwargs={"device_id": device_id}),
            format="json",
        )
        assert disconnect.status_code == status.HTTP_200_OK

        _auth(api_client, monitored["tokens"])
        second = api_client.post(
            reverse("device-pair-initiate"),
            {
                "device_name": "Kid Phone",
                "platform": "android",
                "device_fingerprint": "fp-repair-1",
            },
            format="json",
        )
        _auth(api_client, monitor["tokens"])
        repaired = api_client.post(
            reverse("device-pair-complete"),
            {
                "pairing_code": second.data["pairing_code"],
                "consent_scopes": ["location", "battery"],
                "consent_version": "1.0.0",
            },
            format="json",
        )
        assert repaired.status_code == status.HTTP_201_CREATED
        assert repaired.data["device"]["status"] == "active"

    def test_complete_rejects_unsupported_consent_version(self, api_client):
        monitored = _register(api_client, "ver-kid@example.com", "Kid Ver")
        monitor = _register(api_client, "ver-parent@example.com", "Family Ver")
        _auth(api_client, monitored["tokens"])
        initiate = api_client.post(
            reverse("device-pair-initiate"),
            {
                "device_name": "Kid Phone",
                "platform": "android",
                "device_fingerprint": "fp-ver-1",
            },
            format="json",
        )
        _auth(api_client, monitor["tokens"])
        complete = api_client.post(
            reverse("device-pair-complete"),
            {
                "pairing_code": initiate.data["pairing_code"],
                "consent_scopes": ["location"],
                "consent_version": "9.9.9",
            },
            format="json",
        )
        assert complete.status_code == status.HTTP_400_BAD_REQUEST
