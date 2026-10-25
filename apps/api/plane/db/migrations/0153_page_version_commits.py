"""Page versions become commits: only versions someone committed show in the history."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0152_remove_task_weights"),
    ]

    operations = [
        # existing versions were saved automatically while typing: they stay stored but out of the history
        migrations.AddField(
            model_name="pageversion",
            name="is_committed",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="pageversion",
            name="message",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
    ]
