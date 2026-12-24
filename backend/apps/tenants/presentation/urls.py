from django.urls import path

from apps.tenants.presentation.views.subscription_views import (
    CurrentSubscriptionView,
    MemberListCreateView,
    PlanListView,
    QuoteView,
    SubscribeView,
    WorkspaceCreateView,
)

urlpatterns = [
    path("plans/", PlanListView.as_view(), name="subscription-plans"),
    path("current/", CurrentSubscriptionView.as_view(), name="subscription-current"),
    path("quote/", QuoteView.as_view(), name="subscription-quote"),
    path("subscribe/", SubscribeView.as_view(), name="subscription-subscribe"),
    path("workspaces/", WorkspaceCreateView.as_view(), name="workspace-create"),
    path("members/", MemberListCreateView.as_view(), name="workspace-members"),
]
