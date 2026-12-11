# The deadline checks look up a workspace's work items due on given days (every minute): an index keeps that small.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0197_deadline_default_due_time"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="issue",
            index=models.Index(fields=["workspace", "target_date"], name="issue_workspace_due_idx"),
        ),
    ]
