"""
Public projects are open to the whole workspace: every active non-guest member is a member of each public project
without being invited (plane.utils.directors.grant_public_project_access keeps this true from now on). This gives
the people already in a workspace their membership in the public projects that exist today.
"""

from django.db import migrations
from django.db.models import Min

ADMIN = 20
MEMBER = 15
PUBLIC = 2


def open_public_projects(apps, schema_editor):
    Project = apps.get_model("db", "Project")
    ProjectMember = apps.get_model("db", "ProjectMember")
    ProjectUserProperty = apps.get_model("db", "ProjectUserProperty")
    WorkspaceMember = apps.get_model("db", "WorkspaceMember")

    public_projects = Project.objects.filter(network=PUBLIC, archived_at__isnull=True, deleted_at__isnull=True)
    by_workspace = {}
    for project_id, workspace_id in public_projects.values_list("id", "workspace_id"):
        by_workspace.setdefault(workspace_id, []).append(project_id)

    for workspace_id, project_ids in by_workspace.items():
        base_roles = dict(
            WorkspaceMember.objects.filter(
                workspace_id=workspace_id,
                is_active=True,
                role__gte=MEMBER,
                deleted_at__isnull=True,
                member__is_bot=False,
            ).values_list("member_id", "role")
        )
        if not base_roles:
            continue
        existing = {
            (row.project_id, row.member_id): row
            for row in ProjectMember.objects.filter(
                project_id__in=project_ids, member_id__in=list(base_roles), deleted_at__isnull=True
            )
        }
        new_rows = []
        for project_id in project_ids:
            for member_id, base_role in base_roles.items():
                role = ADMIN if base_role == ADMIN else MEMBER
                row = existing.get((project_id, member_id))
                if row is None:
                    new_rows.append(
                        ProjectMember(project_id=project_id, workspace_id=workspace_id, member_id=member_id, role=role)
                    )
                elif not row.is_active:
                    row.is_active = True
                    row.role = role
                    row.director_access = False
                    row.save(update_fields=["is_active", "role", "director_access"])
        ProjectMember.objects.bulk_create(new_rows, batch_size=500, ignore_conflicts=True)

        # the per-person project settings ProjectMember.save() makes (historical models don't run it)
        have_props = set(
            ProjectUserProperty.objects.filter(
                project_id__in=project_ids, user_id__in=list(base_roles), deleted_at__isnull=True
            ).values_list("project_id", "user_id")
        )
        lowest = dict(
            ProjectUserProperty.objects.filter(workspace_id=workspace_id, deleted_at__isnull=True)
            .values("user_id")
            .annotate(low=Min("sort_order"))
            .values_list("user_id", "low")
        )
        props = []
        for row in new_rows:
            if (row.project_id, row.member_id) in have_props:
                continue
            low = lowest.get(row.member_id)
            sort_order = low - 10000 if low is not None else 65535
            lowest[row.member_id] = sort_order
            props.append(
                ProjectUserProperty(
                    workspace_id=workspace_id, project_id=row.project_id, user_id=row.member_id, sort_order=sort_order
                )
            )
        ProjectUserProperty.objects.bulk_create(props, batch_size=500, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0159_member_admin_and_see_all_projects"),
    ]

    operations = [
        migrations.RunPython(open_public_projects, migrations.RunPython.noop),
    ]
