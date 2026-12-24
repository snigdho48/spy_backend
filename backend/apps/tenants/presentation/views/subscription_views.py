from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.application.services.auth_service import AuthenticationService
from apps.tenants.application.services.workspace_service import (
    MembershipService,
    SubscriptionService,
    WorkspaceService,
)
from apps.tenants.domain.plan_catalog import (
    feature_to_dict,
    list_features,
    list_plans,
    plan_to_dict,
)
from apps.tenants.presentation.serializers.tenant_serializers import (
    MemberInviteSerializer,
    QuoteSerializer,
    SubscribeSerializer,
    WorkspaceCreateSerializer,
)
from apps.tenants.infrastructure.models.membership import TenantMembership
from core.domain.exceptions import EntityNotFoundError, PermissionDeniedError


class TenantMixin:
    def get_membership(self):
        if not hasattr(self, "_cached_membership"):
            self._cached_membership = AuthenticationService().get_user_membership(
                self.request.user
            )
        return self._cached_membership

    def get_tenant(self):
        membership = self.get_membership()
        if not membership:
            raise EntityNotFoundError("No active tenant membership")
        return membership.tenant


class PlanListView(APIView):
    def get(self, request):
        plans = [plan_to_dict(p) for p in list_plans()]
        features = [feature_to_dict(f) for f in list_features()]
        return Response(
            {
                "plans": plans,
                "features": features,
                "billing_interval": "month",
                "price_formula": "(package_price_per_user + selected_feature_prices) * monitored_users",
            }
        )


class CurrentSubscriptionView(APIView):
    def get(self, request):
        membership = AuthenticationService().get_user_membership(request.user)
        if not membership:
            return Response(
                {
                    "has_workspace": False,
                    "needs_workspace": True,
                    "subscription": None,
                }
            )

        tenant = membership.tenant
        subscription = SubscriptionService().get_tenant_subscription(tenant)
        return Response(
            {
                "has_workspace": True,
                "needs_workspace": False,
                "tenant": {
                    "id": tenant.id,
                    "name": tenant.name,
                    "slug": tenant.slug,
                },
                "role": membership.role,
                "subscription": subscription,
            }
        )


class QuoteView(APIView):
    def post(self, request):
        serializer = QuoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quote = SubscriptionService().quote(
            plan_code=serializer.validated_data["plan_code"],
            monitored_seats=serializer.validated_data.get("monitored_seats", 1),
            feature_codes=serializer.validated_data.get("feature_codes") or [],
        )
        return Response({"quote": quote})


class SubscribeView(TenantMixin, APIView):
    PLAN_CHANGE_ROLES = (
        TenantMembership.Role.OWNER,
        TenantMembership.Role.ADMIN,
    )

    def post(self, request):
        serializer = SubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = self.get_membership()
        if not membership:
            raise EntityNotFoundError("No active tenant membership")
        if membership.role not in self.PLAN_CHANGE_ROLES:
            raise PermissionDeniedError(
                "Only workspace owners or admins can change the plan"
            )
        tenant = membership.tenant
        service = SubscriptionService()
        tenant = service.subscribe(
            tenant=tenant,
            plan_code=serializer.validated_data["plan_code"],
            monitored_seats=serializer.validated_data.get("monitored_seats", 1),
            feature_codes=serializer.validated_data.get("feature_codes") or [],
            require_payment=True,
        )
        subscription = service.get_tenant_subscription(tenant)
        return Response(
            {
                "subscription": subscription,
                "pending_payment": subscription.get("pending_payment"),
                "payment_required": subscription.get("payment_required", False),
            }
        )


class WorkspaceCreateView(APIView):
    def post(self, request):
        serializer = WorkspaceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tenant = WorkspaceService().create_workspace(
            user=request.user,
            name=serializer.validated_data["name"],
        )
        subscription = SubscriptionService().get_tenant_subscription(tenant)
        membership = AuthenticationService().get_user_membership(request.user)
        return Response(
            {
                "tenant": {
                    "id": tenant.id,
                    "name": tenant.name,
                    "slug": tenant.slug,
                },
                "role": membership.role if membership else "owner",
                "subscription": subscription,
            },
            status=status.HTTP_201_CREATED,
        )


class MemberListCreateView(TenantMixin, APIView):
    def get(self, request):
        tenant = self.get_tenant()
        return Response({"results": MembershipService().list_members(tenant)})

    def post(self, request):
        serializer = MemberInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = MembershipService().invite_member(
            tenant=self.get_tenant(),
            actor=request.user,
            email=serializer.validated_data["email"],
            role=serializer.validated_data["role"],
        )
        return Response(
            {
                "member": {
                    "user_id": str(membership.user_id),
                    "email": membership.user.email,
                    "full_name": membership.user.full_name,
                    "role": membership.role,
                }
            },
            status=status.HTTP_201_CREATED,
        )
