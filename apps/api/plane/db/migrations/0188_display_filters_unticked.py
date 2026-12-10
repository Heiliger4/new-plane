from django.db import migrations

# each person's saved layout settings: "Show sub-work items" and "Show empty groups" start unticked
MODELS = [
    "ProjectUserProperty",
    "CycleUserProperties",
    "ModuleUserProperties",
    "WorkspaceUserProperties",
    "ProjectTeamUserProperties",
]


def untick(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        for name in MODELS:
            table = apps.get_model("db", name)._meta.db_table
            cursor.execute(
                f'UPDATE "{table}" SET display_filters = display_filters || '
                "'{\"sub_issue\": false, \"show_empty_groups\": false}'::jsonb"
            )


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0187_qa_defects_from_work_items"),
    ]

    operations = [migrations.RunPython(untick, migrations.RunPython.noop)]
