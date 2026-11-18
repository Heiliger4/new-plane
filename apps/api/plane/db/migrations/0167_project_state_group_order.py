from django.db import migrations, models


class Migration(migrations.Migration):
    """Projects can reorder their state groups; empty keeps the standard order."""

    dependencies = [
        ("db", "0166_on_hold_state_group"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="state_group_order",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
