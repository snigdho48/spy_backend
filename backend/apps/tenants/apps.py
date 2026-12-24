from django.apps import AppConfig


class TenantsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.tenants"
    label = "tenants"

    def ready(self) -> None:
        from django.db.models.signals import post_delete, post_save

        from apps.tenants.domain.plan_catalog import invalidate_catalog_cache
        from apps.tenants.infrastructure.models.catalog import PackageFeature, PackagePlan

        def _clear_catalog_cache(**kwargs) -> None:
            invalidate_catalog_cache()

        post_save.connect(
            _clear_catalog_cache,
            sender=PackagePlan,
            dispatch_uid="tenants_catalog_plan_save",
        )
        post_delete.connect(
            _clear_catalog_cache,
            sender=PackagePlan,
            dispatch_uid="tenants_catalog_plan_delete",
        )
        post_save.connect(
            _clear_catalog_cache,
            sender=PackageFeature,
            dispatch_uid="tenants_catalog_feature_save",
        )
        post_delete.connect(
            _clear_catalog_cache,
            sender=PackageFeature,
            dispatch_uid="tenants_catalog_feature_delete",
        )
