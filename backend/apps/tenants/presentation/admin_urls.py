from django.urls import path

from apps.tenants.presentation.views.admin_views import (
    AdminFeatureDetailView,
    AdminFeatureListView,
    AdminOverviewView,
    AdminPackageDetailView,
    AdminPackageListView,
    AdminSessionView,
    AdminUserDetailView,
    AdminUserListView,
    AdminWorkspaceDetailView,
    AdminWorkspaceListView,
)

urlpatterns = [
    path("session/", AdminSessionView.as_view(), name="admin-session"),
    path("overview/", AdminOverviewView.as_view(), name="admin-overview"),
    path("users/", AdminUserListView.as_view(), name="admin-users"),
    path("users/<uuid:user_id>/", AdminUserDetailView.as_view(), name="admin-user-detail"),
    path("workspaces/", AdminWorkspaceListView.as_view(), name="admin-workspaces"),
    path(
        "workspaces/<uuid:tenant_id>/",
        AdminWorkspaceDetailView.as_view(),
        name="admin-workspace-detail",
    ),
    path("packages/", AdminPackageListView.as_view(), name="admin-packages"),
    path("packages/<slug:code>/", AdminPackageDetailView.as_view(), name="admin-package-detail"),
    path("features/", AdminFeatureListView.as_view(), name="admin-features"),
    path("features/<slug:code>/", AdminFeatureDetailView.as_view(), name="admin-feature-detail"),
]
