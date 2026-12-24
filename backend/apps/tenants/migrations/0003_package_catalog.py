from django.db import migrations, models
import uuid


def seed_catalog(apps, schema_editor):
    PackagePlan = apps.get_model("tenants", "PackagePlan")
    PackageFeature = apps.get_model("tenants", "PackageFeature")

    plans = [
        {
            "code": "free",
            "name": "Free",
            "price_per_user_usd": "0.00",
            "max_devices": 1,
            "max_members": 2,
            "event_retention_days": 7,
            "trial_days": 30,
            "marketing_features": [
                "30-day free trial",
                "1 monitored user",
                "All monitoring features during the trial",
                "7-day event history",
            ],
        },
        {
            "code": "personal",
            "name": "Personal",
            "price_per_user_usd": "4.99",
            "max_devices": 5,
            "max_members": 3,
            "event_retention_days": 30,
            "trial_days": 0,
            "marketing_features": [
                "For one household",
                "1 to 5 monitored users",
                "Monthly billing",
                "Pick only the features you need",
            ],
        },
        {
            "code": "family",
            "name": "Family",
            "price_per_user_usd": "3.49",
            "max_devices": 15,
            "max_members": 10,
            "event_retention_days": 90,
            "trial_days": 0,
            "marketing_features": [
                "For larger families",
                "1 to 15 monitored users",
                "Lower per-user package price",
                "Pick only the features you need",
            ],
        },
        {
            "code": "distributor",
            "name": "Distributor",
            "price_per_user_usd": "1.99",
            "max_devices": 200,
            "max_members": 50,
            "event_retention_days": 365,
            "trial_days": 0,
            "marketing_features": [
                "For resellers and organizations",
                "1 to 200 monitored users",
                "Lowest per-user package price",
                "Pick only the features you need",
            ],
        },
    ]
    for item in plans:
        PackagePlan.objects.update_or_create(code=item["code"], defaults=item)

    features = [
        ("location", "Location", "Live location and location history.", "1.00"),
        ("battery", "Battery", "Battery level and charging state.", "0.25"),
        ("network", "Network", "Connected Wi-Fi/mobile network info.", "0.25"),
        ("device_info", "Device info", "Model, OS version and device status.", "0.25"),
        ("app_usage", "App usage", "Which apps are used and for how long.", "0.50"),
        ("notifications", "Notifications", "Incoming notification summaries.", "0.50"),
        ("call_log", "Call log", "Recent call history (no audio).", "0.75"),
        ("sms", "SMS", "SMS metadata and flagged-keyword matches.", "0.75"),
        ("messaging", "Messaging", "Messaging-app metadata and flagged matches.", "0.75"),
        ("sim", "SIM", "SIM card and carrier changes.", "0.40"),
        ("contacts", "Contacts", "Address-book names, phone numbers, and emails.", "0.60"),
        ("screen", "Live screen", "Consent-based live screen view while enrolled.", "1.50"),
        ("camera", "Live camera", "Consent-based live camera view while enrolled.", "1.50"),
        ("microphone", "Live microphone", "Consent-based live microphone while enrolled.", "1.25"),
    ]
    for code, name, description, price in features:
        PackageFeature.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "description": description,
                "price_per_user_usd": price,
                "included_in_free": True,
                "is_active_listing": True,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("tenants", "0002_package_billing"),
    ]

    operations = [
        migrations.CreateModel(
            name="PackagePlan",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("code", models.SlugField(max_length=32, unique=True)),
                ("name", models.CharField(max_length=64)),
                ("price_per_user_usd", models.DecimalField(decimal_places=2, default=0, max_digits=8)),
                ("max_devices", models.PositiveIntegerField(default=1)),
                ("max_members", models.PositiveIntegerField(default=2)),
                ("event_retention_days", models.PositiveIntegerField(default=7)),
                ("trial_days", models.PositiveIntegerField(default=0)),
                ("marketing_features", models.JSONField(blank=True, default=list)),
                ("is_active_listing", models.BooleanField(default=True)),
            ],
            options={
                "db_table": "tenants_package_plan",
                "ordering": ["price_per_user_usd", "code"],
            },
        ),
        migrations.CreateModel(
            name="PackageFeature",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("code", models.SlugField(max_length=32, unique=True)),
                ("name", models.CharField(max_length=64)),
                ("description", models.TextField(blank=True)),
                ("price_per_user_usd", models.DecimalField(decimal_places=2, default=0, max_digits=8)),
                ("included_in_free", models.BooleanField(default=False)),
                ("is_active_listing", models.BooleanField(default=True)),
            ],
            options={
                "db_table": "tenants_package_feature",
                "ordering": ["name"],
            },
        ),
        migrations.RunPython(seed_catalog, migrations.RunPython.noop),
    ]
