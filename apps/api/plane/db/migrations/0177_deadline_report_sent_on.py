from django.db import migrations, models


class Migration(migrations.Migration):
    """The evening report of the day's missed deadlines: which day it last went out (adds one empty column)."""

    dependencies = [
        ("db", "0176_deadline_dates_and_levels"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspacedeadlinesetting",
            name="report_sent_on",
            field=models.DateField(blank=True, null=True),
        ),
    ]
