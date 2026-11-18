"""
A teamspace's work items open as a board (one column per state) by default, like a project's (0162) and a cycle's or
module's (0163): everyone's saved layout for teamspace work items is switched to the board once; people can switch back
to the list afterwards, and that choice is kept. Saved views keep the layout they were saved with.
"""

from django.db import migrations


def switch_to_board(apps, schema_editor):
    ProjectTeamUserProperties = apps.get_model("db", "ProjectTeamUserProperties")
    changed = []
    for row in ProjectTeamUserProperties.objects.exclude(display_filters__layout="kanban").only(
        "id", "display_filters"
    ):
        filters = dict(row.display_filters or {})
        filters["layout"] = "kanban"
        # a board needs columns: by state unless the person already grouped it some other way
        if not filters.get("group_by"):
            filters["group_by"] = "state"
        # the same grouping twice isn't possible on a board
        if filters.get("sub_group_by") == filters["group_by"]:
            filters["sub_group_by"] = None
        row.display_filters = filters
        changed.append(row)
    ProjectTeamUserProperties.objects.bulk_update(changed, ["display_filters"], batch_size=500)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0163_cycles_and_modules_open_as_a_board"),
    ]

    operations = [
        migrations.RunPython(switch_to_board, migrations.RunPython.noop),
    ]
