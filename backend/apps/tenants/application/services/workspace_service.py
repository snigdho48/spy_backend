import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.infrastructure.models.user import User
from apps.tenants.domain.plan_catalog import (
    free_feature_codes,
    get_feature,
    get_plan,
    quote_price,
)
from apps.tenants.infrastructure.models.membership import TenantMembership
from apps.tenants.infrastructure.models.tenant import Tenant
from core.domain.exceptions import ConflictError, EntityNotFoundError, ValidationError


class WorkspaceService:
    """Creates a workspace (tenant + owner membership) for users without one."""

    STAGING_SLUG_PREFIX = "device-staging-"

    @classmethod
    def is_staging_tenant(cls, tenant: Tenant) -> bool:
        return tenant.slug.startswith(cls.STAGING_SLUG_PREFIX)

    def get_or_create_staging_tenant(self, user: User) -> Tenant:
        """Personal staging tenant for devices awaiting monitor approval.

        Monitored devices may use a separate account without a monitoring workspace.
        Pending devices are stored here until an approver completes pairing.
        """
        membership = (
            TenantMembership.objects.select_related("tenant")
            .filter(
                user=user,
                tenant__slug=f"device-staging-{user.id}",
            )
            .first()
        )
        if membership:
            return membership.tenant

        slug = f"device-staging-{user.id}"
        with transaction.atomic():
            tenant = Tenant.objects.create(
                id=uuid.uuid4(),
                name="Device pairing",
                slug=slug,
                plan=Tenant.Plan.FREE,
                is_active=True,
                monitored_seats=1,
                selected_features=free_feature_codes(),
                trial_ends_at=timezone.now() + timedelta(days=30),
            )
            TenantMembership.objects.create(
                tenant=tenant,
                user=user,
                role=TenantMembership.Role.OWNER,
            )
        return tenant

    def create_workspace(self, *, user: User, name: str) -> Tenant:
        name = (name or "").strip()
        if not name:
            raise ValidationError("Workspace name is required")

        if TenantMembership.objects.filter(user=user, tenant__is_active=True).exists():
            raise ConflictError("You already belong to an active workspace")

        base_slug = slugify(name) or "workspace"
        slug = base_slug
        counter = 1
        while Tenant.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{counter}"
            counter += 1

        with transaction.atomic():
            tenant = Tenant.objects.create(
                id=uuid.uuid4(),
                name=name,
                slug=slug,
                plan=Tenant.Plan.FREE,
                is_active=True,
                monitored_seats=1,
                selected_features=free_feature_codes(),
                trial_ends_at=timezone.now() + timedelta(days=30),
            )
            TenantMembership.objects.create(
                tenant=tenant,
                user=user,
                role=TenantMembership.Role.OWNER,
            )
        return tenant


class SubscriptionService:
    def _plan_for(self, tenant: Tenant):
        return get_plan(tenant.plan) or get_plan(Tenant.Plan.FREE)

    def _selected_features(self, tenant: Tenant) -> list[str]:
        plan = self._plan_for(tenant)
        if plan and plan.code == "free":
            return free_feature_codes()
        stored = tenant.selected_features or []
        return [code for code in stored if get_feature(code)]

    def trial_expired(self, tenant: Tenant) -> bool:
        plan = self._plan_for(tenant)
        if not plan or plan.code != "free":
            return False
        if tenant.trial_ends_at is None:
            return False
        return timezone.now() >= tenant.trial_ends_at

    def get_tenant_subscription(self, tenant: Tenant) -> dict:
        plan = self._plan_for(tenant)
        features = self._selected_features(tenant)
        seats = tenant.monitored_seats or 1
        try:
            quote = quote_price(
                plan_code=plan.code if plan else Tenant.Plan.FREE,
                monitored_seats=seats,
                feature_codes=features,
            )
        except ValueError:
            quote = quote_price(
                plan_code=Tenant.Plan.FREE,
                monitored_seats=1,
                feature_codes=free_feature_codes(),
            )

        trial_expired = self.trial_expired(tenant)
        is_active = bool(tenant.is_active) and not trial_expired
        return {
            "plan_code": plan.code if plan else tenant.plan,
            "plan_name": plan.name if plan else tenant.plan,
            "is_active": is_active,
            "price_monthly_usd": quote["price_monthly_usd"],
            "price_per_user_usd": quote["package_price_per_user_usd"],
            "feature_price_per_user_usd": quote["feature_price_per_user_usd"],
            "unit_price_usd": quote["unit_price_usd"],
            "max_devices": seats if plan and plan.code != "free" else (plan.max_devices if plan else 1),
            "max_members": plan.max_members if plan else 2,
            "monitored_seats": quote["monitored_seats"],
            "event_retention_days": plan.event_retention_days if plan else 7,
            "features": features,
            "feature_labels": [
                get_feature(code).name for code in features if get_feature(code)
            ],
            "billing_interval": tenant.billing_interval or "month",
            "trial_ends_at": tenant.trial_ends_at.isoformat() if tenant.trial_ends_at else None,
            "trial_expired": trial_expired,
        }

    def quote(
        self,
        *,
        plan_code: str,
        monitored_seats: int,
        feature_codes: list[str],
    ) -> dict:
        plan = get_plan(plan_code)
        if not plan:
            raise ValidationError(f"Unknown plan: {plan_code}")
        seats = int(monitored_seats or 1)
        if plan.code != "free":
            if seats < 1 or seats > plan.max_devices:
                raise ValidationError(
                    f"{plan.name} allows 1 to {plan.max_devices} monitored users"
                )
            if not feature_codes:
                raise ValidationError("Select at least one feature")
        try:
            return quote_price(
                plan_code=plan.code,
                monitored_seats=seats,
                feature_codes=feature_codes,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def subscribe(
        self,
        *,
        tenant: Tenant,
        plan_code: str,
        monitored_seats: int = 1,
        feature_codes: list[str] | None = None,
    ) -> Tenant:
        plan = get_plan(plan_code)
        if not plan:
            raise ValidationError(f"Unknown plan: {plan_code}")

        quote = self.quote(
            plan_code=plan.code,
            monitored_seats=monitored_seats,
            feature_codes=feature_codes or [],
        )

        from apps.devices.infrastructure.models.device import Device

        active_count = Device.objects.filter(
            tenant=tenant,
            status__in=[Device.Status.PENDING, Device.Status.ACTIVE],
        ).count()
        if active_count > quote["monitored_seats"]:
            raise ValidationError(
                f"This workspace already has {active_count} monitored devices. "
                f"Choose at least {active_count} users."
            )

        tenant.plan = plan.code
        tenant.monitored_seats = quote["monitored_seats"]
        tenant.selected_features = quote["feature_codes"]
        tenant.billing_interval = "month"
        tenant.is_active = True
        if plan.code == "free":
            if tenant.trial_ends_at is None:
                tenant.trial_ends_at = timezone.now() + timedelta(days=plan.trial_days or 30)
        else:
            tenant.trial_ends_at = None
        tenant.save(
            update_fields=[
                "plan",
                "monitored_seats",
                "selected_features",
                "billing_interval",
                "is_active",
                "trial_ends_at",
                "updated_at",
            ]
        )
        return tenant

    def ensure_tenant_can_add_device(self, tenant: Tenant) -> None:
        from apps.devices.infrastructure.models.device import Device

        if self.trial_expired(tenant):
            raise ValidationError(
                "The 30-day free trial has ended. Choose a paid package to add devices."
            )
        if not tenant.is_active:
            raise ValidationError(
                "Workspace subscription is inactive. Choose a plan to continue."
            )

        plan = self._plan_for(tenant)
        seat_limit = 1 if (plan and plan.code == "free") else (tenant.monitored_seats or 1)
        active_count = Device.objects.filter(
            tenant=tenant,
            status__in=[Device.Status.PENDING, Device.Status.ACTIVE],
        ).count()
        if active_count >= seat_limit:
            raise ValidationError(
                f"Device limit reached ({seat_limit}) for {plan.name if plan else tenant.plan} plan. "
                "Upgrade your subscription to add more devices."
            )

    def ensure_features_allowed(self, tenant: Tenant, consent_scopes: list[str]) -> None:
        allowed = set(self._selected_features(tenant))
        blocked = [scope for scope in consent_scopes if scope not in allowed]
        if blocked:
            raise ValidationError(
                "These features are not included in the current package: "
                + ", ".join(blocked)
            )
