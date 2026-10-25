# Two-factor sign-in is now required per member (one by one or in bulk) instead of for a whole workspace.
# Members of workspaces that required it keep being required; nobody else is asked for a code any more.

from django.db import migrations, models


def workspace_to_members(apps, schema_editor):
    Workspace = apps.get_model("db", "Workspace")
    WorkspaceMember = apps.get_model("db", "WorkspaceMember")
    required = Workspace.objects.filter(require_two_factor=True).values_list("id", flat=True)
    WorkspaceMember.objects.filter(workspace_id__in=list(required)).update(require_two_factor=True)


def members_to_workspace(apps, schema_editor):
    Workspace = apps.get_model("db", "Workspace")
    WorkspaceMember = apps.get_model("db", "WorkspaceMember")
    required = WorkspaceMember.objects.filter(require_two_factor=True).values_list("workspace_id", flat=True)
    Workspace.objects.filter(id__in=list(set(required))).update(require_two_factor=True)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0141_security_hardening"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspacemember",
            name="require_two_factor",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(workspace_to_members, members_to_workspace),
        migrations.RemoveField(
            model_name="workspace",
            name="require_two_factor",
        ),
    ]
