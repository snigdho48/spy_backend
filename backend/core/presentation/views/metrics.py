"""Prometheus metrics export, optionally gated by METRICS_TOKEN."""

import hmac

from django.conf import settings
from django.http import HttpResponseForbidden
from django_prometheus.exports import ExportToDjangoView


def _provided_token(request) -> str:
    auth = request.META.get("HTTP_AUTHORIZATION", "")
    if auth.startswith("Bearer ") and auth[7:].strip():
        return auth[7:].strip()
    return (request.GET.get("token") or "").strip()


def metrics_view(request):
    expected = (getattr(settings, "METRICS_TOKEN", "") or "").strip()
    if expected:
        provided = _provided_token(request)
        if not provided or not hmac.compare_digest(provided, expected):
            return HttpResponseForbidden("metrics token required")
    return ExportToDjangoView(request)
