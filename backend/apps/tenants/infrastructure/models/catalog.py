from django.db import models

from core.infrastructure.models.base import BaseModel


class PackagePlan(BaseModel):
    code = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=64)
    price_per_user_usd = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    max_devices = models.PositiveIntegerField(default=1)
    max_members = models.PositiveIntegerField(default=2)
    event_retention_days = models.PositiveIntegerField(default=7)
    trial_days = models.PositiveIntegerField(default=0)
    marketing_features = models.JSONField(default=list, blank=True)
    is_active_listing = models.BooleanField(default=True)

    class Meta:
        db_table = "tenants_package_plan"
        ordering = ["price_per_user_usd", "code"]

    def __str__(self) -> str:
        return self.name


class PackageFeature(BaseModel):
    code = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=64)
    description = models.TextField(blank=True)
    price_per_user_usd = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    included_in_free = models.BooleanField(default=False)
    is_active_listing = models.BooleanField(default=True)

    class Meta:
        db_table = "tenants_package_feature"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
