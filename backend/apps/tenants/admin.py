"""Django admin for tenants and memberships."""

from django.contrib import admin

from apps.tenants.models import (
    PackageFeature,
    PackagePlan,
    SubscriptionPayment,
    Tenant,
    TenantMembership,
)

_IDENTITY_FIELDS = ("id", "created_at", "updated_at")


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "plan",
        "monitored_seats",
        "is_active",
        "trial_ends_at",
        "created_at",
    )
    list_filter = ("plan", "is_active")
    search_fields = ("name", "slug")
    ordering = ("name",)
    readonly_fields = _IDENTITY_FIELDS
    date_hierarchy = "created_at"
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "name",
                    "slug",
                    "plan",
                    "monitored_seats",
                    "selected_features",
                    "billing_interval",
                    "trial_ends_at",
                    "paid_until",
                    "is_active",
                )
            },
        ),
        ("Identity", {"fields": _IDENTITY_FIELDS}),
    )


@admin.register(TenantMembership)
class TenantMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "tenant", "role", "created_at")
    list_filter = ("role", "tenant")
    search_fields = ("user__email", "user__full_name", "tenant__name", "tenant__slug")
    list_select_related = ("user", "tenant")
    autocomplete_fields = ("user", "tenant")
    ordering = ("-created_at",)
    readonly_fields = _IDENTITY_FIELDS


@admin.register(PackagePlan)
class PackagePlanAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "price_per_user_usd",
        "max_devices",
        "trial_days",
        "is_active_listing",
    )
    list_filter = ("is_active_listing",)
    search_fields = ("code", "name")
    readonly_fields = _IDENTITY_FIELDS


@admin.register(PackageFeature)
class PackageFeatureAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "price_per_user_usd",
        "included_in_free",
        "is_active_listing",
    )
    list_filter = ("included_in_free", "is_active_listing")
    search_fields = ("code", "name")
    readonly_fields = _IDENTITY_FIELDS


@admin.register(SubscriptionPayment)
class SubscriptionPaymentAdmin(admin.ModelAdmin):
    list_display = (
        "tenant",
        "plan_code",
        "amount_usd",
        "status",
        "monitored_seats",
        "created_at",
    )
    list_filter = ("status", "plan_code")
    search_fields = ("tenant__name", "tenant__slug", "plan_code")
    list_select_related = ("tenant", "confirmed_by")
    readonly_fields = _IDENTITY_FIELDS
    ordering = ("-created_at",)
