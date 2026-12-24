from django.db import models

from core.infrastructure.models.base import BaseModel


class SubscriptionPayment(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    tenant = models.ForeignKey(
        "tenants.Tenant",
        on_delete=models.CASCADE,
        related_name="subscription_payments",
    )
    plan_code = models.CharField(max_length=32)
    monitored_seats = models.PositiveIntegerField(default=1)
    feature_codes = models.JSONField(default=list, blank=True)
    amount_usd = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    period_start = models.DateTimeField(null=True, blank=True)
    period_end = models.DateTimeField(null=True, blank=True)
    confirmed_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="confirmed_subscription_payments",
    )

    class Meta:
        db_table = "tenants_subscription_payment"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.tenant_id} {self.plan_code} {self.status}"
