# Team leads and directors hear who in their teamspace became idle at a time the workspace sets.

import datetime

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0199_custom_admin_roles_hold_ticked"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspacedeadlinesetting",
            name="idle_alert_time",
            field=models.TimeField(db_default=datetime.time(9, 0), default=datetime.time(9, 0)),
        ),
        migrations.AddField(
            model_name="workspacedeadlinesetting",
            name="idle_alert_sent_on",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="workspacedeadlinesetting",
            name="idle_alerted_ids",
            field=models.JSONField(blank=True, db_default=[], default=list),
        ),
    ]
