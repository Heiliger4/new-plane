"""
On Hold is a state group of its own, between Started and Completed, next to (not instead of) the basic ones.
New projects get its three states; migration 0166 gives them to existing projects. That part only runs with
migrations on: pytest --migrations --create-db plane/tests/contract/app/test_state_on_hold_app.py
"""

from uuid import uuid4

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from rest_framework import status

from plane.db.models import Project, State, StateGroup
from plane.utils.order_queryset import STATE_ORDER
from plane.utils.performance.timer import FALLBACK_STOP_GROUPS

ON_HOLD_NAMES = {"Internal On Hold", "3rd Party On Hold", "Parked"}


@pytest.mark.contract
class TestOnHoldStateGroup:
    @pytest.mark.django_db
    def test_new_projects_get_the_on_hold_states_and_keep_the_basic_ones(self, session_client, workspace):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/", {"name": "Hold", "identifier": "HLD"}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        project = Project.objects.get(name="Hold")
        on_hold = State.objects.filter(project=project, group=StateGroup.ON_HOLD.value)
        assert set(on_hold.values_list("name", flat=True)) == ON_HOLD_NAMES
        cancelled = State.objects.get(project=project, group=StateGroup.CANCELLED.value)
        assert cancelled.name == "Cancelled"

    @pytest.mark.django_db
    def test_more_on_hold_states_can_be_added(self, session_client, workspace):
        session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/", {"name": "Hold", "identifier": "HLD"}, format="json"
        )
        project = Project.objects.get(name="Hold")
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/states/",
            {"name": "Waiting on client", "color": "#A855F7", "group": "on_hold"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert State.objects.filter(project=project, group="on_hold").count() == 4

    def test_on_hold_sits_between_started_and_completed_and_stops_the_timer(self):
        assert STATE_ORDER.index("started") < STATE_ORDER.index("on_hold") < STATE_ORDER.index("completed")
        assert StateGroup.ON_HOLD.value in FALLBACK_STOP_GROUPS


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


def migrations_enabled():
    return "db" in MigrationExecutor(connection).loader.migrated_apps


@pytest.mark.contract
@pytest.mark.django_db(transaction=True)
def test_existing_projects_get_the_on_hold_states():
    if not migrations_enabled():
        pytest.skip("needs --migrations")
    apps = migrate([("db", "0165_global_team_appear_on_dashboard")])
    User = apps.get_model("db", "User")
    Workspace = apps.get_model("db", "Workspace")
    Project = apps.get_model("db", "Project")
    OldState = apps.get_model("db", "State")

    uid = uuid4().hex[:8]
    user = User._base_manager.create(email=f"hold-{uid}@eaglelionsystems.com", username=f"hold_{uid}")
    workspace = Workspace._base_manager.create(name="Hold", slug=f"hold-{uid}", owner=user)
    plain = Project._base_manager.create(name="Plain", identifier="PLN", workspace=workspace)
    parked = Project._base_manager.create(name="Parked", identifier="PRK", workspace=workspace)
    OldState._base_manager.create(name="Cancelled", project=plain, workspace=workspace, group="cancelled")
    # a project that already has a "Parked" state keeps it and doesn't get a second one
    OldState._base_manager.create(name="parked", project=parked, workspace=workspace, group="started")

    migrate([("db", "0166_on_hold_state_group")])
    try:
        assert (
            set(State.all_state_objects.filter(project_id=plain.id, group="on_hold").values_list("name", flat=True))
            == ON_HOLD_NAMES
        )
        assert State.all_state_objects.get(project_id=plain.id, name="Cancelled").group == "cancelled"
        assert set(
            State.all_state_objects.filter(project_id=parked.id, group="on_hold").values_list("name", flat=True)
        ) == {"Internal On Hold", "3rd Party On Hold"}
        assert State.all_state_objects.get(project_id=parked.id, name="parked").group == "started"
    finally:
        migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
