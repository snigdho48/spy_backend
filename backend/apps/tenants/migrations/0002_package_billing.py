from datetime import timedelta

from django.db import migrations, models
from django.utils import timezone


def seed_trial_and_legacy_plans(apps, schema_editor):
    Tenant = apps.get_model("tenants", "Tenant")
    now = timezone.now()
    for tenant in Tenant.objects.all():
        updates = []
        if tenant.plan == "pro":
            tenant.plan = "personal"
            updates.append("plan")
        elif tenant.plan == "enterprise":
            tenant.plan = "distributor"
            updates.append("plan")
        if tenant.plan == "free" and tenant.trial_ends_at is None:
            start = tenant.created_at or now
            tenant.trial_ends_at = start + timedelta(days=30)
            updates.append("trial_ends_at")
        if not tenant.monitored_seats:
            tenant.monitored_seats = 1
            updates.append("monitored_seats")
        if updates:
            tenant.save(update_fields=updates)


class Migration(migrations.Migration):
    dependencies = [
        ("tenants", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="tenant",
            name="billing_interval",
            field=models.CharField(default="month", max_length=16),
        ),
        migrations.AddField(
            model_name="tenant",
            name="monitored_seats",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name="tenant",
            name="selected_features",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="tenant",
            name="trial_ends_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="tenant",
            name="plan",
            field=models.CharField(
                choices=[
                    ("free", "Free"),
                    ("personal", "Personal"),
                    ("family", "Family"),
                    ("distributor", "Distributor"),
                    ("pro", "Pro"),
                    ("enterprise", "Enterprise"),
                ],
                default="free",
                max_length=32,
            ),
        ),
        migrations.RunPython(seed_trial_and_legacy_plans, migrations.RunPython.noop),
    ]
