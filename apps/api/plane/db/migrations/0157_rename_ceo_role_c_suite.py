"""
The built-in CEO role is now called C-Suite. Built-in role names are stored per workspace, so existing ones are
renamed; its key stays "ceo", which permissions and members refer to.
"""

from django.db import migrations

OLD = ("CEO", "Everything an Admin can do, plus the CEO's own AI assistant.")
NEW = ("C-Suite", "Everything an Admin can do, plus Griffin, the AI assistant.")


def rename(apps, schema_editor, current, wanted):
    WorkspaceRole = apps.get_model("db", "WorkspaceRole")
    roles = WorkspaceRole.objects.filter(key="ceo", is_system=True)
    roles.filter(name=current[0]).update(name=wanted[0])
    roles.filter(description=current[1]).update(description=wanted[1])


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0156_merge_director_access_announcement_read"),
    ]

    operations = [
        migrations.RunPython(
            lambda apps, schema_editor: rename(apps, schema_editor, OLD, NEW),
            lambda apps, schema_editor: rename(apps, schema_editor, NEW, OLD),
        ),
    ]
