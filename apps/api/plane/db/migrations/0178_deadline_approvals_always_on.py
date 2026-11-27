"""
Deadline approvals are always on, and a work item is overdue the day after its due date (no grace period).

Every workspace gets its setting switched on from now: only deadlines missed from now on open cases, so the work items
that were already overdue don't all open a case (and notify everyone) at once. Workspaces that already had approvals
on keep the moment they were switched on. The grace period goes back to 0 everywhere.
"""

from django.db import migrations, models
from django.utils import timezone


def switch_on(apps, schema_editor):
    Workspace = apps.get_model("db", "Workspace")
    Setting = apps.get_model("db", "WorkspaceDeadlineSetting")
    now = timezone.now()
    have = set(Setting.objects.values_list("workspace_id", flat=True))
    Setting.objects.bulk_create(
        [
            Setting(workspace_id=workspace_id, enabled=True, enabled_at=now)
            for workspace_id in Workspace.objects.exclude(id__in=have).values_list("id", flat=True)
        ]
    )
    Setting.objects.filter(enabled=False).update(enabled=True, enabled_at=now)
    Setting.objects.filter(enabled_at__isnull=True).update(enabled_at=now)
    Setting.objects.exclude(grace_days=0).update(grace_days=0)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0177_deadline_report_sent_on"),
    ]

    operations = [
        migrations.AlterField(
            model_name="workspacedeadlinesetting",
            name="enabled",
            field=models.BooleanField(default=True),
        ),
        # nothing to undo: going back leaves approvals on, as an admin could have left them
        migrations.RunPython(switch_on, migrations.RunPython.noop),
    ]
