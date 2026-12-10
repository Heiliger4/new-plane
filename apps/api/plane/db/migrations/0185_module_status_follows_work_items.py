# A module's status follows its work items from now on: modules whose work is all finished become Completed once.

from django.db import migrations
from django.db.models import Count, Q

OPEN_STATUSES = ("backlog", "planned", "in-progress", "paused")


def complete_finished_modules(apps, schema_editor):
    Issue = apps.get_model("db", "Issue")
    Module = apps.get_model("db", "Module")
    counts = (
        Issue._default_manager.filter(
            deleted_at__isnull=True,
            archived_at__isnull=True,
            is_draft=False,
            project__archived_at__isnull=True,
            issue_module__deleted_at__isnull=True,
            issue_module__module__status__in=OPEN_STATUSES,
            issue_module__module__deleted_at__isnull=True,
            issue_module__module__archived_at__isnull=True,
        )
        .exclude(state__group="triage")
        .values("issue_module__module_id")
        .annotate(
            total=Count("id", distinct=True),
            finished=Count("id", distinct=True, filter=Q(state__group__in=("completed", "cancelled"))),
        )
    )
    done = [row["issue_module__module_id"] for row in counts if row["total"] and row["finished"] == row["total"]]
    Module._default_manager.filter(pk__in=done).update(status="completed")


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0184_direct_messages"),
    ]

    operations = [
        migrations.RunPython(complete_finished_modules, migrations.RunPython.noop),
    ]
