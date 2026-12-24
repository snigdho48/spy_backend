from decimal import Decimal, InvalidOperation

from django.db.models import Count, Prefetch, Q
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.infrastructure.models.user import User
from apps.devices.infrastructure.models.device import Device
from apps.tenants.application.services.workspace_service import (
    SubscriptionService,
    payment_to_dict,
)
from apps.tenants.infrastructure.models.billing import SubscriptionPayment
from apps.tenants.infrastructure.models.catalog import PackageFeature, PackagePlan
from apps.tenants.infrastructure.models.membership import TenantMembership
from apps.tenants.infrastructure.models.tenant import Tenant
from core.domain.exceptions import EntityNotFoundError, ValidationError


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _as_money(value, field: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a number") from exc
    if amount < 0:
        raise ValidationError(f"{field} cannot be negative")
    return amount.quantize(Decimal("0.01"))


def _as_positive_int(value, field: str, *, minimum: int = 0) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be an integer") from exc
    if number < minimum:
        raise ValidationError(f"{field} must be at least {minimum}")
    return number


def _user_payload(user: User) -> dict:
    membership = (
        TenantMembership.objects.select_related("tenant")
        .filter(user=user, tenant__is_active=True)
        .order_by("created_at")
        .first()
    )
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "created_at": user.created_at.isoformat(),
        "workspace": (
            {
                "id": str(membership.tenant_id),
                "name": membership.tenant.name,
                "role": membership.role,
                "plan": membership.tenant.plan,
            }
            if membership
            else None
        ),
    }


def _workspace_payload(tenant: Tenant) -> dict:
    subscription = SubscriptionService().get_tenant_subscription(tenant)
    device_count = getattr(tenant, "active_device_count", None)
    if device_count is None:
        device_count = Device.objects.filter(
            tenant=tenant,
            status__in=[Device.Status.PENDING, Device.Status.ACTIVE],
        ).count()
    memberships = getattr(tenant, "prefetched_memberships", None)
    if memberships is None:
        memberships = tenant.memberships.select_related("user").all()
    members = [
        {
            "user_id": str(m.user_id),
            "email": m.user.email,
            "full_name": m.user.full_name,
            "role": m.role,
        }
        for m in memberships
    ]
    pending_rows = getattr(tenant, "prefetched_pending_payments", None)
    pending = pending_rows[0] if pending_rows else None
    if pending_rows is None:
        pending = SubscriptionService().get_pending_payment(tenant)
    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "slug": tenant.slug,
        "plan": tenant.plan,
        "is_active": tenant.is_active,
        "monitored_seats": tenant.monitored_seats,
        "selected_features": tenant.selected_features or [],
        "trial_ends_at": tenant.trial_ends_at.isoformat() if tenant.trial_ends_at else None,
        "paid_until": tenant.paid_until.isoformat() if tenant.paid_until else None,
        "pending_payment": payment_to_dict(pending) if pending else subscription.get("pending_payment"),
        "device_count": device_count,
        "member_count": len(members),
        "members": members,
        "subscription": subscription,
        "created_at": tenant.created_at.isoformat(),
    }


def _package_payload(plan: PackagePlan) -> dict:
    return {
        "id": str(plan.id),
        "code": plan.code,
        "name": plan.name,
        "price_per_user_usd": float(plan.price_per_user_usd),
        "max_devices": plan.max_devices,
        "max_members": plan.max_members,
        "event_retention_days": plan.event_retention_days,
        "trial_days": plan.trial_days,
        "marketing_features": plan.marketing_features or [],
        "is_active_listing": plan.is_active_listing,
    }


def _feature_payload(feature: PackageFeature) -> dict:
    return {
        "id": str(feature.id),
        "code": feature.code,
        "name": feature.name,
        "description": feature.description,
        "price_per_user_usd": float(feature.price_per_user_usd),
        "included_in_free": feature.included_in_free,
        "is_active_listing": feature.is_active_listing,
    }


class AdminSessionView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response({"user": _user_payload(request.user)})


class AdminOverviewView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(
            {
                "users": User.objects.count(),
                "active_users": User.objects.filter(is_active=True).count(),
                "staff_users": User.objects.filter(is_staff=True).count(),
                "workspaces": Tenant.objects.count(),
                "active_workspaces": Tenant.objects.filter(is_active=True).count(),
                "devices": Device.objects.filter(
                    status__in=[Device.Status.PENDING, Device.Status.ACTIVE]
                ).count(),
                "packages": PackagePlan.objects.count(),
                "features": PackageFeature.objects.count(),
            }
        )


class AdminUserListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        users = User.objects.all().order_by("-created_at")
        if query:
            users = users.filter(Q(email__icontains=query) | Q(full_name__icontains=query))
        return Response({"results": [_user_payload(user) for user in users[:200]]})


class AdminUserDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, user_id):
        user = User.objects.filter(pk=user_id).first()
        if not user:
            raise EntityNotFoundError("User not found")
        return Response({"user": _user_payload(user)})

    def patch(self, request, user_id):
        user = User.objects.filter(pk=user_id).first()
        if not user:
            raise EntityNotFoundError("User not found")
        if user.id == request.user.id and "is_active" in request.data and not _as_bool(request.data.get("is_active")):
            raise ValidationError("You cannot deactivate your own staff account")
        if user.id == request.user.id and "is_staff" in request.data and not _as_bool(request.data.get("is_staff")):
            raise ValidationError("You cannot remove your own staff access")
        if user.is_superuser and not request.user.is_superuser:
            raise ValidationError("Only a superuser can change a superuser account")
        if (
            user.is_staff
            and user.id != request.user.id
            and "is_active" in request.data
            and not _as_bool(request.data.get("is_active"))
            and not request.user.is_superuser
        ):
            raise ValidationError("Only a superuser can deactivate another staff account")

        updates = []
        if "full_name" in request.data:
            user.full_name = str(request.data.get("full_name") or "")
            updates.append("full_name")
        if "is_active" in request.data:
            user.is_active = _as_bool(request.data.get("is_active"))
            updates.append("is_active")
        if "is_staff" in request.data:
            if not request.user.is_superuser:
                raise ValidationError("Only a superuser can change staff access")
            user.is_staff = _as_bool(request.data.get("is_staff"))
            updates.append("is_staff")
        if updates:
            updates.append("updated_at")
            user.save(update_fields=updates)
        return Response({"user": _user_payload(user)})


class AdminWorkspaceListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        tenants = (
            Tenant.objects.all()
            .annotate(
                active_device_count=Count(
                    "devices",
                    filter=Q(devices__status__in=[Device.Status.PENDING, Device.Status.ACTIVE]),
                )
            )
            .prefetch_related(
                Prefetch(
                    "memberships",
                    queryset=TenantMembership.objects.select_related("user"),
                    to_attr="prefetched_memberships",
                ),
                Prefetch(
                    "subscription_payments",
                    queryset=SubscriptionPayment.objects.filter(
                        status=SubscriptionPayment.Status.PENDING
                    ).order_by("-created_at"),
                    to_attr="prefetched_pending_payments",
                ),
            )
            .order_by("-created_at")
        )
        if query:
            tenants = tenants.filter(Q(name__icontains=query) | Q(slug__icontains=query))
        return Response({"results": [_workspace_payload(tenant) for tenant in tenants[:200]]})


class AdminWorkspaceDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, tenant_id):
        tenant = Tenant.objects.filter(pk=tenant_id).first()
        if not tenant:
            raise EntityNotFoundError("Workspace not found")
        return Response({"workspace": _workspace_payload(tenant)})

    def patch(self, request, tenant_id):
        tenant = Tenant.objects.filter(pk=tenant_id).first()
        if not tenant:
            raise EntityNotFoundError("Workspace not found")

        desired_active = tenant.is_active
        if "is_active" in request.data:
            desired_active = _as_bool(request.data.get("is_active"))
            tenant.is_active = desired_active
            tenant.save(update_fields=["is_active", "updated_at"])

        if request.data.get("confirm_payment"):
            SubscriptionService().confirm_pending_payment(
                tenant,
                confirmed_by=request.user,
            )
            tenant.refresh_from_db()

        plan_code = request.data.get("plan_code")
        seats = (
            _as_positive_int(request.data.get("monitored_seats"), "monitored_seats", minimum=1)
            if "monitored_seats" in request.data
            else (tenant.monitored_seats or 1)
        )
        features = (
            request.data.get("feature_codes")
            if "feature_codes" in request.data
            else (tenant.selected_features or [])
        )
        if plan_code or "monitored_seats" in request.data or "feature_codes" in request.data:
            SubscriptionService().subscribe(
                tenant=tenant,
                plan_code=plan_code or tenant.plan,
                monitored_seats=seats,
                feature_codes=features or [],
                require_payment=False,
                activate=desired_active,
                confirmed_by=request.user,
            )
            tenant.refresh_from_db()
            if tenant.is_active != desired_active:
                tenant.is_active = desired_active
                tenant.save(update_fields=["is_active", "updated_at"])

        return Response({"workspace": _workspace_payload(tenant)})


class AdminPackageListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        plans = PackagePlan.objects.all()
        return Response({"results": [_package_payload(plan) for plan in plans]})

    def post(self, request):
        code = str(request.data.get("code") or "").strip().lower()
        name = str(request.data.get("name") or "").strip()
        if not code or not name:
            raise ValidationError("Package code and name are required")
        if PackagePlan.objects.filter(code=code).exists():
            raise ValidationError("A package with this code already exists")
        plan = PackagePlan.objects.create(
            code=code,
            name=name,
            price_per_user_usd=_as_money(request.data.get("price_per_user_usd") or 0, "price_per_user_usd"),
            max_devices=_as_positive_int(request.data.get("max_devices") or 1, "max_devices", minimum=1),
            max_members=_as_positive_int(request.data.get("max_members") or 2, "max_members", minimum=1),
            event_retention_days=_as_positive_int(
                request.data.get("event_retention_days") or 7,
                "event_retention_days",
                minimum=1,
            ),
            trial_days=_as_positive_int(request.data.get("trial_days") or 0, "trial_days"),
            marketing_features=request.data.get("marketing_features") or [],
            is_active_listing=_as_bool(request.data.get("is_active_listing", True)),
        )
        return Response({"package": _package_payload(plan)}, status=201)


class AdminPackageDetailView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, code):
        plan = PackagePlan.objects.filter(code=code).first()
        if not plan:
            raise EntityNotFoundError("Package not found")
        if "name" in request.data:
            plan.name = str(request.data.get("name") or "").strip() or plan.name
        if "price_per_user_usd" in request.data:
            plan.price_per_user_usd = _as_money(request.data.get("price_per_user_usd"), "price_per_user_usd")
        if "max_devices" in request.data:
            plan.max_devices = _as_positive_int(request.data.get("max_devices"), "max_devices", minimum=1)
        if "max_members" in request.data:
            plan.max_members = _as_positive_int(request.data.get("max_members"), "max_members", minimum=1)
        if "event_retention_days" in request.data:
            plan.event_retention_days = _as_positive_int(
                request.data.get("event_retention_days"),
                "event_retention_days",
                minimum=1,
            )
        if "trial_days" in request.data:
            plan.trial_days = _as_positive_int(request.data.get("trial_days"), "trial_days")
        if "marketing_features" in request.data:
            plan.marketing_features = request.data.get("marketing_features") or []
        if "is_active_listing" in request.data:
            plan.is_active_listing = _as_bool(request.data.get("is_active_listing"))
        plan.save()
        return Response({"package": _package_payload(plan)})


class AdminFeatureListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        features = PackageFeature.objects.all()
        return Response({"results": [_feature_payload(feature) for feature in features]})

    def post(self, request):
        code = str(request.data.get("code") or "").strip().lower()
        name = str(request.data.get("name") or "").strip()
        if not code or not name:
            raise ValidationError("Feature code and name are required")
        if PackageFeature.objects.filter(code=code).exists():
            raise ValidationError("A feature with this code already exists")
        feature = PackageFeature.objects.create(
            code=code,
            name=name,
            description=str(request.data.get("description") or ""),
            price_per_user_usd=_as_money(request.data.get("price_per_user_usd") or 0, "price_per_user_usd"),
            included_in_free=_as_bool(request.data.get("included_in_free", False)),
            is_active_listing=_as_bool(request.data.get("is_active_listing", True)),
        )
        return Response({"feature": _feature_payload(feature)}, status=201)


class AdminFeatureDetailView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, code):
        feature = PackageFeature.objects.filter(code=code).first()
        if not feature:
            raise EntityNotFoundError("Feature not found")
        if "name" in request.data:
            feature.name = str(request.data.get("name") or "").strip() or feature.name
        if "description" in request.data:
            feature.description = str(request.data.get("description") or "")
        if "price_per_user_usd" in request.data:
            feature.price_per_user_usd = _as_money(
                request.data.get("price_per_user_usd"),
                "price_per_user_usd",
            )
        if "included_in_free" in request.data:
            feature.included_in_free = _as_bool(request.data.get("included_in_free"))
        if "is_active_listing" in request.data:
            feature.is_active_listing = _as_bool(request.data.get("is_active_listing"))
        feature.save()
        return Response({"feature": _feature_payload(feature)})
