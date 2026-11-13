"""
A project's work items open as a board (one column per state) by default: everyone's saved layout for project work
items is switched to the board once; people can switch back to the list afterwards, and that choice is kept.
"""

from django.db import migrations


def switch_to_board(apps, schema_editor):
    ProjectUserProperty = apps.get_model("db", "ProjectUserProperty")
    changed = []
    for row in ProjectUserProperty.objects.exclude(display_filters__layout="kanban").only("id", "display_filters"):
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
    ProjectUserProperty.objects.bulk_update(changed, ["display_filters"], batch_size=500)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0161_projects_are_private_by_default"),
    ]

    operations = [
        migrations.RunPython(switch_to_board, migrations.RunPython.noop),
    ]
