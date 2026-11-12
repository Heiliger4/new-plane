"""
Admins manage members (edit names, reactivate, delete for good, reset passwords): new audit actions.

"See all projects" is a role permission now. Admin-level roles (Admin, C-Suite, Director) always hold it; directors
already had access to every project, so admins and the C-Suite get it here: a hidden membership (director access)
in every project they are not already a member of. Member-level roles get it only when an admin ticks it.
"""

from django.db import migrations, models

ADMIN = 20


def admins_see_all_projects(apps, schema_editor):
    Project = apps.get_model("db", "Project")
    ProjectMember = apps.get_model("db", "ProjectMember")
    WorkspaceMember = apps.get_model("db", "WorkspaceMember")

    admins = WorkspaceMember.objects.filter(
        is_active=True, role=ADMIN, deleted_at__isnull=True, member__is_bot=False
    ).values_list("workspace_id", "member_id")
    by_workspace = {}
    for workspace_id, member_id in admins:
        by_workspace.setdefault(workspace_id, set()).add(member_id)

    for workspace_id, member_ids in by_workspace.items():
        project_ids = list(
            Project.objects.filter(workspace_id=workspace_id, deleted_at__isnull=True).values_list("id", flat=True)
        )
        existing = {
            (row.project_id, row.member_id): row
            for row in ProjectMember.objects.filter(
                project_id__in=project_ids, member_id__in=member_ids, deleted_at__isnull=True
            )
        }
        new_rows = []
        for project_id in project_ids:
            for member_id in member_ids:
                row = existing.get((project_id, member_id))
                if row is None:
                    new_rows.append(
                        ProjectMember(
                            project_id=project_id,
                            workspace_id=workspace_id,
                            member_id=member_id,
                            role=ADMIN,
                            director_access=True,
                        )
                    )
                elif not row.is_active:
                    row.is_active = True
                    row.role = ADMIN
                    row.director_access = True
                    row.save(update_fields=["is_active", "role", "director_access"])
        ProjectMember.objects.bulk_create(new_rows, batch_size=500, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0158_projects_and_people_follow_workspace_timezone"),
    ]

    operations = [
        migrations.AlterField(
            model_name="userauditlog",
            name="action",
            field=models.CharField(
                choices=[
                    ("USER_DIRECT_CREATED", "User Directly Created"),
                    ("PASSWORD_CHANGE_FORCED", "Password Change Forced"),
                    ("FORCED_PASSWORD_CHANGED", "Forced Password Changed"),
                    ("TELEGRAM_DISCONNECTED_BY_ADMIN", "Telegram Disconnected By Admin"),
                    ("PASSWORD_RESET_BY_ADMIN", "Password Reset By Admin"),
                    ("MEMBER_DETAILS_UPDATED", "Member Details Updated"),
                    ("MEMBER_SUSPENDED", "Member Suspended"),
                    ("MEMBER_REACTIVATED", "Member Reactivated"),
                    ("MEMBER_DELETED", "Member Deleted"),
                ],
                max_length=64,
            ),
        ),
        migrations.RunPython(admins_see_all_projects, migrations.RunPython.noop),
    ]
