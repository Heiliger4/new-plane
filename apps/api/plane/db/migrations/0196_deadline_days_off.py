# Days off (holidays) the deadline working days skip, besides Saturdays and Sundays.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0195_plan_status_module_narrowed"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspacedeadlinesetting",
            name="days_off",
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
    ]
