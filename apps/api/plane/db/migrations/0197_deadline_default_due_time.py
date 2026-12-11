# A due date without a due time is due at the workspace's default due time.

import datetime

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0196_deadline_days_off"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspacedeadlinesetting",
            name="default_due_time",
            field=models.TimeField(db_default=datetime.time(18, 0), default=datetime.time(18, 0)),
        ),
    ]
