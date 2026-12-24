"""Predefined subscription packages — single source of truth."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.core.cache import cache

_PLANS_CACHE_KEY = "spy_love:catalog:plans"
_FEATURES_CACHE_KEY = "spy_love:catalog:features"
_CATALOG_TTL_SECONDS = 300


def invalidate_catalog_cache() -> None:
    cache.delete_many([_PLANS_CACHE_KEY, _FEATURES_CACHE_KEY])


def _money(value: float | int | str | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


@dataclass(frozen=True)
class PlanDefinition:
    code: str
    name: str
    price_per_user_usd: Decimal
    max_devices: int
    max_members: int
    event_retention_days: int
    features: tuple[str, ...]
    trial_days: int = 0
    is_active_listing: bool = True

    @property
    def price_monthly_usd(self) -> Decimal:
        return self.price_per_user_usd


@dataclass(frozen=True)
class FeatureDefinition:
    code: str
    name: str
    description: str
    price_per_user_usd: Decimal
    included_in_free: bool = False


PLAN_CATALOG: dict[str, PlanDefinition] = {
    "free": PlanDefinition(
        code="free",
        name="Free",
        price_per_user_usd=_money(0),
        max_devices=1,
        max_members=2,
        event_retention_days=7,
        trial_days=30,
        features=(
            "30-day free trial",
            "1 monitored user",
            "All monitoring features during the trial",
            "7-day event history",
        ),
    ),
    "personal": PlanDefinition(
        code="personal",
        name="Personal",
        price_per_user_usd=_money("4.99"),
        max_devices=5,
        max_members=3,
        event_retention_days=30,
        features=(
            "For one household",
            "1 to 5 monitored users",
            "Monthly billing",
            "Pick only the features you need",
        ),
    ),
    "family": PlanDefinition(
        code="family",
        name="Family",
        price_per_user_usd=_money("3.49"),
        max_devices=15,
        max_members=10,
        event_retention_days=90,
        features=(
            "For larger families",
            "1 to 15 monitored users",
            "Lower per-user package price",
            "Pick only the features you need",
        ),
    ),
    "distributor": PlanDefinition(
        code="distributor",
        name="Distributor",
        price_per_user_usd=_money("1.99"),
        max_devices=200,
        max_members=50,
        event_retention_days=365,
        features=(
            "For resellers and organizations",
            "1 to 200 monitored users",
            "Lowest per-user package price",
            "Pick only the features you need",
        ),
    ),
}

FEATURE_CATALOG: dict[str, FeatureDefinition] = {
    "location": FeatureDefinition(
        code="location",
        name="Location",
        description="Live location and location history.",
        price_per_user_usd=_money("1.00"),
        included_in_free=True,
    ),
    "battery": FeatureDefinition(
        code="battery",
        name="Battery",
        description="Battery level and charging state.",
        price_per_user_usd=_money("0.25"),
        included_in_free=True,
    ),
    "network": FeatureDefinition(
        code="network",
        name="Network",
        description="Connected Wi-Fi/mobile network info.",
        price_per_user_usd=_money("0.25"),
        included_in_free=True,
    ),
    "device_info": FeatureDefinition(
        code="device_info",
        name="Device info",
        description="Model, OS version and device status.",
        price_per_user_usd=_money("0.25"),
        included_in_free=True,
    ),
    "app_usage": FeatureDefinition(
        code="app_usage",
        name="App usage",
        description="Which apps are used and for how long.",
        price_per_user_usd=_money("0.50"),
        included_in_free=True,
    ),
    "notifications": FeatureDefinition(
        code="notifications",
        name="Notifications",
        description="Incoming notification summaries.",
        price_per_user_usd=_money("0.50"),
        included_in_free=True,
    ),
    "call_log": FeatureDefinition(
        code="call_log",
        name="Call log",
        description="Recent call history (no audio).",
        price_per_user_usd=_money("0.75"),
        included_in_free=True,
    ),
    "sms": FeatureDefinition(
        code="sms",
        name="SMS",
        description="SMS metadata and flagged-keyword matches.",
        price_per_user_usd=_money("0.75"),
        included_in_free=True,
    ),
    "messaging": FeatureDefinition(
        code="messaging",
        name="Messaging",
        description="Messaging-app metadata and flagged matches.",
        price_per_user_usd=_money("0.75"),
        included_in_free=True,
    ),
    "sim": FeatureDefinition(
        code="sim",
        name="SIM",
        description="SIM card and carrier changes.",
        price_per_user_usd=_money("0.40"),
        included_in_free=True,
    ),
    "contacts": FeatureDefinition(
        code="contacts",
        name="Contacts",
        description="Address-book names, phone numbers, and emails.",
        price_per_user_usd=_money("0.60"),
        included_in_free=True,
    ),
    "screen": FeatureDefinition(
        code="screen",
        name="Live screen",
        description="Consent-based live screen view while enrolled.",
        price_per_user_usd=_money("1.50"),
        included_in_free=True,
    ),
    "camera": FeatureDefinition(
        code="camera",
        name="Live camera",
        description="Consent-based live camera view while enrolled.",
        price_per_user_usd=_money("1.50"),
        included_in_free=True,
    ),
    "microphone": FeatureDefinition(
        code="microphone",
        name="Live microphone",
        description="Consent-based live microphone while enrolled.",
        price_per_user_usd=_money("1.25"),
        included_in_free=True,
    ),
}

# Old catalog codes still stored on existing workspaces.
LEGACY_PLAN_MAP = {
    "pro": "personal",
    "enterprise": "distributor",
}


def resolve_plan_code(code: str) -> str:
    return LEGACY_PLAN_MAP.get(code, code)


def _plan_from_row(row) -> PlanDefinition:
    return PlanDefinition(
        code=row.code,
        name=row.name,
        price_per_user_usd=_money(row.price_per_user_usd),
        max_devices=row.max_devices,
        max_members=row.max_members,
        event_retention_days=row.event_retention_days,
        features=tuple(row.marketing_features or ()),
        trial_days=row.trial_days,
        is_active_listing=row.is_active_listing,
    )


def _feature_from_row(row) -> FeatureDefinition:
    return FeatureDefinition(
        code=row.code,
        name=row.name,
        description=row.description,
        price_per_user_usd=_money(row.price_per_user_usd),
        included_in_free=row.included_in_free,
    )


def _db_plans() -> list[PlanDefinition] | None:
    cached = cache.get(_PLANS_CACHE_KEY)
    if isinstance(cached, dict) and "plans" in cached:
        return cached["plans"]
    try:
        from apps.tenants.infrastructure.models.catalog import PackagePlan

        rows = list(PackagePlan.objects.all())
    except Exception:
        return None
    plans = [_plan_from_row(row) for row in rows] if rows else None
    cache.set(_PLANS_CACHE_KEY, {"plans": plans}, _CATALOG_TTL_SECONDS)
    return plans


def _db_catalog_ready() -> bool:
    plans = _db_plans()
    features = _db_features()
    return plans is not None or features is not None


def _db_features() -> list[FeatureDefinition] | None:
    cached = cache.get(_FEATURES_CACHE_KEY)
    if isinstance(cached, dict) and "features" in cached:
        return cached["features"]
    try:
        from apps.tenants.infrastructure.models.catalog import PackageFeature

        if not PackageFeature.objects.exists():
            cache.set(_FEATURES_CACHE_KEY, {"features": None}, _CATALOG_TTL_SECONDS)
            return None
        rows = list(PackageFeature.objects.filter(is_active_listing=True))
    except Exception:
        return None
    features = [_feature_from_row(row) for row in rows]
    cache.set(_FEATURES_CACHE_KEY, {"features": features}, _CATALOG_TTL_SECONDS)
    return features


def get_plan(code: str, *, listed_only: bool = False) -> PlanDefinition | None:
    resolved = resolve_plan_code(code)
    db_plans = _db_plans()
    plan = None
    if db_plans is not None:
        for candidate in db_plans:
            if candidate.code == resolved:
                plan = candidate
                break
    else:
        plan = PLAN_CATALOG.get(resolved)
    if plan is None:
        return None
    if listed_only and not plan.is_active_listing:
        return None
    return plan


def list_plans() -> list[PlanDefinition]:
    db_plans = _db_plans()
    source = db_plans if db_plans is not None else list(PLAN_CATALOG.values())
    return [p for p in source if p.is_active_listing]


def list_features() -> list[FeatureDefinition]:
    db_features = _db_features()
    if db_features is not None:
        return db_features
    return list(FEATURE_CATALOG.values())


def get_feature(code: str) -> FeatureDefinition | None:
    for feature in list_features():
        if feature.code == code:
            return feature
    if _db_catalog_ready():
        return None
    return FEATURE_CATALOG.get(code)


def free_feature_codes() -> list[str]:
    return [f.code for f in list_features() if f.included_in_free]


def plan_to_dict(plan: PlanDefinition) -> dict:
    return {
        "code": plan.code,
        "name": plan.name,
        "price_monthly_usd": float(plan.price_per_user_usd),
        "price_per_user_usd": float(plan.price_per_user_usd),
        "max_devices": plan.max_devices,
        "max_members": plan.max_members,
        "event_retention_days": plan.event_retention_days,
        "trial_days": plan.trial_days,
        "billing_interval": "month",
        "features": list(plan.features),
    }


def feature_to_dict(feature: FeatureDefinition) -> dict:
    return {
        "code": feature.code,
        "name": feature.name,
        "description": feature.description,
        "price_per_user_usd": float(feature.price_per_user_usd),
        "included_in_free": feature.included_in_free,
    }


def quote_price(
    *,
    plan_code: str,
    monitored_seats: int,
    feature_codes: list[str],
    listed_only: bool = True,
) -> dict:
    plan = get_plan(plan_code, listed_only=listed_only)
    if not plan:
        raise ValueError(f"Unknown plan: {plan_code}")

    seats = int(monitored_seats)
    if plan.code == "free":
        seats = 1
        selected = free_feature_codes()
        package_unit = _money(0)
        feature_unit = _money(0)
    else:
        selected = []
        seen: set[str] = set()
        for code in feature_codes:
            if code in seen:
                continue
            feature = get_feature(code)
            if not feature:
                raise ValueError(f"Unknown feature: {code}")
            seen.add(code)
            selected.append(code)
        package_unit = plan.price_per_user_usd
        feature_unit = sum(
            (get_feature(code).price_per_user_usd for code in selected),
            _money(0),
        )

    unit = package_unit + feature_unit
    total = (unit * seats).quantize(Decimal("0.01"))
    return {
        "plan_code": plan.code,
        "plan_name": plan.name,
        "monitored_seats": seats,
        "feature_codes": selected,
        "package_price_per_user_usd": float(package_unit),
        "feature_price_per_user_usd": float(feature_unit),
        "unit_price_usd": float(unit),
        "price_monthly_usd": float(total),
        "billing_interval": "month",
    }
