"""
The workspace timezone is now the one timezone setting: every project takes its workspace's timezone, and each person
takes the timezone of the workspace they last worked in (or any workspace they belong to).
"""

from django.db import migrations


def follow_workspace_timezone(apps, schema_editor):
    Workspace = apps.get_model("db", "Workspace")
    Project = apps.get_model("db", "Project")
    User = apps.get_model("db", "User")
    WorkspaceMember = apps.get_model("db", "WorkspaceMember")
    Profile = apps.get_model("db", "Profile")

    timezones = dict(Workspace.objects.values_list("id", "timezone"))
    for workspace_id, tz in timezones.items():
        Project.objects.filter(workspace_id=workspace_id).exclude(timezone=tz).update(timezone=tz)

    last_workspace = dict(Profile.objects.exclude(last_workspace_id=None).values_list("user_id", "last_workspace_id"))
    any_workspace = dict(
        WorkspaceMember.objects.filter(is_active=True).order_by("created_at").values_list("member_id", "workspace_id")
    )
    for user_id in set(any_workspace) | set(last_workspace):
        workspace_id = last_workspace.get(user_id)
        if workspace_id not in timezones:
            workspace_id = any_workspace.get(user_id)
        tz = timezones.get(workspace_id)
        if tz:
            User.objects.filter(id=user_id).exclude(user_timezone=tz).update(user_timezone=tz)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0157_rename_ceo_role_c_suite"),
    ]

    operations = [migrations.RunPython(follow_workspace_timezone, migrations.RunPython.noop)]
