"""Directors become Admin-based and reach every project through hidden project memberships."""

from django.db import migrations, models


def directors_are_admins(apps, schema_editor):
    """
    The built-in Director role is based on Admin from now on. Anyone holding it becomes an Admin, as assigning the
    role would make them today; the role's own permissions are kept.
    """
    WorkspaceRole = apps.get_model("db", "WorkspaceRole")
    WorkspaceMember = apps.get_model("db", "WorkspaceMember")
    roles = WorkspaceRole._base_manager.filter(key="director", is_system=True)
    updated = roles.exclude(base_role=20).update(base_role=20)
    promoted = WorkspaceMember._base_manager.filter(custom_role__in=roles).exclude(role=20).update(role=20)
    print(f"\n  Director role moved to Admin in {updated} workspace(s); {promoted} member(s) holding it became Admins.")


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0154_global_team_director"),
    ]

    operations = [
        migrations.AddField(
            model_name="projectmember",
            name="director_access",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(directors_are_admins, migrations.RunPython.noop),
    ]
