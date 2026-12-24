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
from core.domain.exceptions import (
    ConflictError,
    EntityNotFoundError,
    PermissionDeniedError,
    ValidationError,
)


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
                trial_ends_at=timezone.now() + _free_trial_delta(),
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

        if (
            TenantMembership.objects.filter(user=user, tenant__is_active=True)
            .exclude(tenant__slug__startswith=self.STAGING_SLUG_PREFIX)
            .exists()
        ):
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
                trial_ends_at=timezone.now() + _free_trial_delta(),
            )
            TenantMembership.objects.create(
                tenant=tenant,
                user=user,
                role=TenantMembership.Role.OWNER,
            )
        return tenant


def _free_trial_delta() -> timedelta:
    plan = get_plan("free")
    days = plan.trial_days if plan and plan.trial_days else 30
    return timedelta(days=days)


def payment_to_dict(payment) -> dict | None:
    if payment is None:
        return None
    return {
        "id": str(payment.id),
        "plan_code": payment.plan_code,
        "monitored_seats": payment.monitored_seats,
        "feature_codes": payment.feature_codes or [],
        "amount_usd": float(payment.amount_usd),
        "status": payment.status,
        "created_at": payment.created_at.isoformat(),
    }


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
                listed_only=False,
            )
        except ValueError:
            quote = quote_price(
                plan_code=Tenant.Plan.FREE,
                monitored_seats=1,
                feature_codes=free_feature_codes(),
                listed_only=False,
            )

        trial_expired = self.trial_expired(tenant)
        paid_expired = self.paid_period_expired(tenant)
        if paid_expired:
            self.ensure_renewal_payment(tenant)
        pending = self.get_pending_payment(tenant)
        is_active = bool(tenant.is_active) and not trial_expired and not paid_expired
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
            "paid_until": tenant.paid_until.isoformat() if tenant.paid_until else None,
            "paid_expired": paid_expired,
            "pending_payment": payment_to_dict(pending),
            "payment_required": pending is not None,
        }

    def quote(
        self,
        *,
        plan_code: str,
        monitored_seats: int,
        feature_codes: list[str],
    ) -> dict:
        plan = get_plan(plan_code, listed_only=True)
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

    def trial_consumed(self, tenant: Tenant) -> bool:
        if tenant.trial_ends_at is None:
            return False
        return timezone.now() >= tenant.trial_ends_at

    def paid_period_expired(self, tenant: Tenant) -> bool:
        plan = self._plan_for(tenant)
        if not plan or plan.code == "free":
            return False
        if tenant.paid_until is None:
            return False
        return timezone.now() >= tenant.paid_until

    def ensure_renewal_payment(self, tenant: Tenant):
        if not self.paid_period_expired(tenant):
            return self.get_pending_payment(tenant)
        pending = self.get_pending_payment(tenant)
        if pending:
            return pending
        try:
            quote = self.quote(
                plan_code=tenant.plan,
                monitored_seats=tenant.monitored_seats or 1,
                feature_codes=tenant.selected_features or [],
            )
        except ValidationError:
            return None
        self._replace_pending_payment(tenant, quote)
        return self.get_pending_payment(tenant)

    def get_pending_payment(self, tenant: Tenant):
        from apps.tenants.infrastructure.models.billing import SubscriptionPayment

        return (
            SubscriptionPayment.objects.filter(
                tenant=tenant,
                status=SubscriptionPayment.Status.PENDING,
            )
            .order_by("-created_at")
            .first()
        )

    def subscribe(
        self,
        *,
        tenant: Tenant,
        plan_code: str,
        monitored_seats: int = 1,
        feature_codes: list[str] | None = None,
        require_payment: bool = False,
        activate: bool = True,
        confirmed_by=None,
    ) -> Tenant:
        plan = get_plan(plan_code, listed_only=True)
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

        if plan.code == "free":
            if self.trial_consumed(tenant):
                raise ValidationError(
                    "The free trial has already ended. Choose a paid package to continue."
                )
            self._cancel_pending_payments(tenant)
            return self._apply_plan(
                tenant=tenant,
                quote=quote,
                activate=activate,
                paid_until=None,
            )

        if require_payment:
            self._replace_pending_payment(tenant, quote)
            tenant.refresh_from_db()
            return tenant

        paid_until = timezone.now() + timedelta(days=30)
        self._cancel_pending_payments(tenant)
        tenant = self._apply_plan(
            tenant=tenant,
            quote=quote,
            activate=activate,
            paid_until=paid_until,
        )
        self._record_paid_payment(tenant, quote, confirmed_by=confirmed_by, paid_until=paid_until)
        return tenant

    def confirm_pending_payment(self, tenant: Tenant, *, confirmed_by=None) -> Tenant:
        payment = self.get_pending_payment(tenant)
        if payment is None:
            raise ValidationError("This workspace has no pending payment")
        tenant = self.subscribe(
            tenant=tenant,
            plan_code=payment.plan_code,
            monitored_seats=payment.monitored_seats,
            feature_codes=payment.feature_codes or [],
            require_payment=False,
            activate=True,
            confirmed_by=confirmed_by,
        )
        return tenant

    def _apply_plan(self, *, tenant: Tenant, quote: dict, activate: bool, paid_until) -> Tenant:
        plan = get_plan(quote["plan_code"], listed_only=False)
        tenant.plan = quote["plan_code"]
        tenant.monitored_seats = quote["monitored_seats"]
        tenant.selected_features = quote["feature_codes"]
        tenant.billing_interval = "month"
        if activate:
            tenant.is_active = True
        tenant.paid_until = paid_until
        if plan and plan.code == "free" and tenant.trial_ends_at is None:
            tenant.trial_ends_at = timezone.now() + _free_trial_delta()
        tenant.save(
            update_fields=[
                "plan",
                "monitored_seats",
                "selected_features",
                "billing_interval",
                "is_active",
                "trial_ends_at",
                "paid_until",
                "updated_at",
            ]
        )
        return tenant

    def _replace_pending_payment(self, tenant: Tenant, quote: dict) -> None:
        from apps.tenants.infrastructure.models.billing import SubscriptionPayment

        self._cancel_pending_payments(tenant)
        SubscriptionPayment.objects.create(
            tenant=tenant,
            plan_code=quote["plan_code"],
            monitored_seats=quote["monitored_seats"],
            feature_codes=quote["feature_codes"],
            amount_usd=quote["price_monthly_usd"],
            status=SubscriptionPayment.Status.PENDING,
        )

    def _cancel_pending_payments(self, tenant: Tenant) -> None:
        from apps.tenants.infrastructure.models.billing import SubscriptionPayment

        SubscriptionPayment.objects.filter(
            tenant=tenant,
            status=SubscriptionPayment.Status.PENDING,
        ).update(status=SubscriptionPayment.Status.CANCELLED)

    def _record_paid_payment(self, tenant: Tenant, quote: dict, *, confirmed_by, paid_until) -> None:
        from apps.tenants.infrastructure.models.billing import SubscriptionPayment

        SubscriptionPayment.objects.create(
            tenant=tenant,
            plan_code=quote["plan_code"],
            monitored_seats=quote["monitored_seats"],
            feature_codes=quote["feature_codes"],
            amount_usd=quote["price_monthly_usd"],
            status=SubscriptionPayment.Status.PAID,
            period_start=timezone.now(),
            period_end=paid_until,
            confirmed_by=confirmed_by,
        )

    def ensure_monitoring_allowed(self, tenant: Tenant) -> None:
        if not tenant.is_active:
            raise ValidationError(
                "Workspace subscription is inactive. Choose a plan to continue."
            )
        if self.trial_expired(tenant):
            raise ValidationError(
                "The free trial has ended. Choose a paid package to continue monitoring."
            )
        if self.paid_period_expired(tenant):
            raise ValidationError(
                "The monthly package has expired. Renew the package to continue monitoring."
            )

    def close_live_sessions(self, tenant: Tenant, *, reason: str = "subscription_expired") -> None:
        from apps.devices.application.services.live_media_service import LiveMediaService
        from apps.devices.application.services.screen_share_service import ScreenShareService
        from apps.devices.infrastructure.models.device import Device

        screen = ScreenShareService()
        media = LiveMediaService()
        for device in Device.objects.filter(tenant=tenant, status=Device.Status.ACTIVE):
            screen.terminate_open_for_device(device, reason=reason)
            media.close_open_sessions_for_device(device, reason=reason)

    def require_monitoring(self, tenant: Tenant) -> None:
        try:
            self.ensure_monitoring_allowed(tenant)
        except ValidationError:
            self.close_live_sessions(tenant)
            raise

    def ensure_tenant_can_add_device(self, tenant: Tenant) -> None:
        from apps.devices.infrastructure.models.device import Device

        self.require_monitoring(tenant)

        plan = self._plan_for(tenant)
        if plan and plan.code == "free":
            seat_limit = plan.max_devices or 1
        else:
            seat_limit = tenant.monitored_seats or 1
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
        self.require_monitoring(tenant)
        allowed = set(self._selected_features(tenant))
        blocked = [scope for scope in consent_scopes if scope not in allowed]
        if blocked:
            raise ValidationError(
                "These features are not included in the current package: "
                + ", ".join(blocked)
            )


class MembershipService:
    MANAGE_ROLES = (
        TenantMembership.Role.OWNER,
        TenantMembership.Role.ADMIN,
    )
    INVITE_ROLES = (
        TenantMembership.Role.ADMIN,
        TenantMembership.Role.MONITOR,
        TenantMembership.Role.VIEWER,
    )

    def list_members(self, tenant: Tenant) -> list[dict]:
        rows = tenant.memberships.select_related("user").order_by("created_at")
        return [
            {
                "user_id": str(row.user_id),
                "email": row.user.email,
                "full_name": row.user.full_name,
                "role": row.role,
            }
            for row in rows
        ]

    def invite_member(self, *, tenant: Tenant, actor: User, email: str, role: str) -> TenantMembership:
        actor_membership = TenantMembership.objects.filter(user=actor, tenant=tenant).first()
        if not actor_membership or actor_membership.role not in self.MANAGE_ROLES:
            raise PermissionDeniedError("Only workspace owners or admins can invite members")

        SubscriptionService().require_monitoring(tenant)
        cleaned_email = (email or "").strip().lower()
        if not cleaned_email:
            raise ValidationError("Email is required")
        if role not in self.INVITE_ROLES:
            raise ValidationError("Role must be admin, monitor, or viewer")

        plan = get_plan(tenant.plan) or get_plan(Tenant.Plan.FREE)
        member_count = TenantMembership.objects.filter(tenant=tenant).count()
        max_members = plan.max_members if plan else 2
        if member_count >= max_members:
            raise ValidationError(
                f"{plan.name if plan else tenant.plan} allows up to {max_members} workspace members"
            )

        invitee = User.objects.filter(email=cleaned_email, is_active=True).first()
        if not invitee:
            raise ValidationError("That email does not have an account yet")
        existing = (
            TenantMembership.objects.filter(user=invitee, tenant__is_active=True)
            .exclude(tenant__slug__startswith=WorkspaceService.STAGING_SLUG_PREFIX)
            .first()
        )
        if existing:
            raise ConflictError("That user already belongs to a workspace")

        return TenantMembership.objects.create(
            tenant=tenant,
            user=invitee,
            role=role,
        )
