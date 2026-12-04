from django.db import migrations, models

# Each work item's last move to another state, from its history; items never moved keep their creation time.
BACKFILL = """
UPDATE issues
SET state_changed_at = COALESCE(
    (
        SELECT MAX(activity.created_at)
        FROM issue_activities AS activity
        WHERE activity.issue_id = issues.id
          AND activity.field IN ('state', 'closed_to')
          AND activity.deleted_at IS NULL
    ),
    issues.created_at
)
WHERE state_changed_at IS NULL;
"""


class Migration(migrations.Migration):
    """
    Work items remember when they entered their current state, so "newest first" lists show an item moved to another
    state at the top of it (a new nullable column, filled from each item's history).
    """

    dependencies = [
        ("db", "0182_start_and_due_times"),
    ]

    operations = [
        migrations.AddField(
            model_name="issue",
            name="state_changed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunSQL(BACKFILL, migrations.RunSQL.noop),
    ]
