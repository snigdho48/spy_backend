from datetime import timedelta

from django.db import migrations, models
from django.utils import timezone
import django.db.models.deletion
import uuid


def grant_paid_period_and_features(apps, schema_editor):
    Tenant = apps.get_model("tenants", "Tenant")
    PackageFeature = apps.get_model("tenants", "PackageFeature")
    now = timezone.now()
    free_codes = list(
        PackageFeature.objects.filter(included_in_free=True).values_list("code", flat=True)
    )
    for tenant in Tenant.objects.all():
        updates = []
        if tenant.plan in {"personal", "family", "distributor", "pro", "enterprise"}:
            if tenant.paid_until is None:
                tenant.paid_until = now + timedelta(days=30)
                updates.append("paid_until")
            if not tenant.selected_features and free_codes:
                tenant.selected_features = free_codes
                updates.append("selected_features")
        if updates:
            tenant.save(update_fields=updates)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("tenants", "0003_package_catalog"),
    ]

    operations = [
        migrations.AddField(
            model_name="tenant",
            name="paid_until",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="SubscriptionPayment",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("plan_code", models.CharField(max_length=32)),
                ("monitored_seats", models.PositiveIntegerField(default=1)),
                ("feature_codes", models.JSONField(blank=True, default=list)),
                ("amount_usd", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                (
                    "status",
                    models.CharField(
                        choices=[("pending", "Pending"), ("paid", "Paid"), ("cancelled", "Cancelled")],
                        db_index=True,
                        default="pending",
                        max_length=16,
                    ),
                ),
                ("period_start", models.DateTimeField(blank=True, null=True)),
                ("period_end", models.DateTimeField(blank=True, null=True)),
                (
                    "confirmed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="confirmed_subscription_payments",
                        to="accounts.user",
                    ),
                ),
                (
                    "tenant",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="subscription_payments",
                        to="tenants.tenant",
                    ),
                ),
            ],
            options={
                "db_table": "tenants_subscription_payment",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="subscriptionpayment",
            index=models.Index(fields=["tenant", "status"], name="tenants_sub_tenant__7c8a1e_idx"),
        ),
        migrations.RunPython(grant_paid_period_and_features, migrations.RunPython.noop),
    ]
