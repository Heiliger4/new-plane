"""
Migrations 0151/0152 move existing estimates and KPI task weights onto the workspace estimate scale.
The suite runs with --nomigrations, so this test only runs with migrations on:
pytest --migrations --create-db plane/tests/contract/app/test_estimate_scale_migration.py
"""

from uuid import uuid4

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("db", "0150_workspace_admins_admin_in_projects")]
AFTER = [("db", "0152_remove_task_weights")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


def migrations_enabled():
    return "db" in MigrationExecutor(connection).loader.migrated_apps


@pytest.mark.contract
@pytest.mark.django_db(transaction=True)
def test_existing_estimates_and_task_weights_move_to_the_scale():
    if not migrations_enabled():
        pytest.skip("needs --migrations")
    apps = migrate(BEFORE)
    User = apps.get_model("db", "User")
    Workspace = apps.get_model("db", "Workspace")
    Project = apps.get_model("db", "Project")
    State = apps.get_model("db", "State")
    Estimate = apps.get_model("db", "Estimate")
    EstimatePoint = apps.get_model("db", "EstimatePoint")
    Issue = apps.get_model("db", "Issue")
    KPITaskWeight = apps.get_model("db", "KPITaskWeight")
    IssueTaskWeight = apps.get_model("db", "IssueTaskWeight")

    uid = uuid4().hex[:8]
    user = User._base_manager.create(email=f"mig-{uid}@eaglelionsystems.com", username=f"mig_{uid}")
    workspace = Workspace._base_manager.create(name="Migration", slug=f"migration-{uid}", owner=user)
    project = Project._base_manager.create(name="Old", identifier="OLD", workspace=workspace)
    state = State._base_manager.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    old = Estimate._base_manager.create(name="Fibonacci", project=project, workspace=workspace, type="points")
    old_points = {
        key: EstimatePoint._base_manager.create(
            estimate=old, key=key, value=value, project=project, workspace=workspace
        )
        for key, value in [(1, "1"), (2, "2"), (3, "3"), (4, "5"), (5, "8"), (6, "13"), (7, "21")]
    }
    Project._base_manager.filter(pk=project.pk).update(estimate=old)
    KPITaskWeight._base_manager.create(
        workspace=workspace, key="large", label="Large", percentage=80, description="", sort_order=1
    )

    def issue(name, point=None):
        return Issue._base_manager.create(
            name=name, project=project, workspace=workspace, state=state, estimate_point=point, sequence_id=1
        )

    on_three = issue("On level 3", old_points[3])
    on_seven = issue("On a 7th value", old_points[7])
    weighted = issue("Large task weight", old_points[1])
    IssueTaskWeight._base_manager.create(issue=weighted, project=project, workspace=workspace, weight_key="large")

    apps = migrate(AFTER)
    Project = apps.get_model("db", "Project")
    Estimate = apps.get_model("db", "Estimate")
    Issue = apps.get_model("db", "Issue")
    WorkspaceEstimateScale = apps.get_model("db", "WorkspaceEstimateScale")

    project = Project._base_manager.get(pk=project.pk)
    managed = Estimate._base_manager.get(pk=project.estimate_id)
    assert managed.is_workspace_scale and managed.deleted_at is None
    assert Estimate._base_manager.get(pk=old.pk).deleted_at is not None
    assert WorkspaceEstimateScale._base_manager.get(workspace_id=workspace.pk).template == "t_shirt_sizes"

    def level_of(work_item):
        point = Issue._base_manager.get(pk=work_item.pk).estimate_point
        return point.key, point.estimate_id

    assert level_of(on_three) == (3, managed.pk)
    # beyond the six levels: the hardest level
    assert level_of(on_seven) == (6, managed.pk)
    # the task weight wins: Large (8 points) is level 5 (XL, 8 points)
    assert level_of(weighted) == (5, managed.pk)
