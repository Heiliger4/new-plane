"""
Roles made in the workspace on Admin access now hold only the permissions ticked for them. Until now they held every
permission whatever was ticked, so each keeps what it held: every permission but the C-Suite's assistant, plus a ticked
"Change a passed due date".
"""

from django.db import migrations

# the permissions an admin-based custom role held until now (all but assistant.use and deadlines.change_passed_date)
HELD = [
    "activity_log.view",
    "analytics.view",
    "dashboard.view_executive",
    "kpi.assign_directors",
    "kpi.manage_templates",
    "kpi.rate_team_leads",
    "kpi.recalculate",
    "kpi.view_all_scores",
    "pages.remove_documents",
    "pages.upload_documents",
    "performance.manage_spotlight",
    "projects.view_all",
    "roles.manage",
]
TICKED_ONLY = {"deadlines.change_passed_date"}


def keep_what_they_held(apps, schema_editor):
    WorkspaceRole = apps.get_model("db", "WorkspaceRole")
    for role in WorkspaceRole.objects.filter(is_system=False, base_role=20):
        ticked = {key for key in role.permissions or [] if key in TICKED_ONLY}
        role.permissions = sorted(set(HELD) | ticked)
        role.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [("db", "0198_issue_workspace_due_index")]

    operations = [migrations.RunPython(keep_what_they_held, migrations.RunPython.noop)]
