from django.db import migrations
from django.db.models import Exists, OuterRef


def workspace_admins_are_project_admins(apps, schema_editor):
    """Workspace admins are admins in every project they are in."""
    ProjectMember = apps.get_model("db", "ProjectMember")
    WorkspaceMember = apps.get_model("db", "WorkspaceMember")
    is_admin = WorkspaceMember.objects.filter(
        workspace_id=OuterRef("workspace_id"),
        member_id=OuterRef("member_id"),
        role=20,
        is_active=True,
        deleted_at__isnull=True,
    )
    ProjectMember.objects.filter(Exists(is_admin), deleted_at__isnull=True).exclude(role=20).update(role=20)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0149_page_shared_can_edit"),
    ]

    operations = [
        migrations.RunPython(workspace_admins_are_project_admins, migrations.RunPython.noop),
    ]
