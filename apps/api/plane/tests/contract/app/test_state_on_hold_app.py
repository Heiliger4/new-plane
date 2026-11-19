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

    @pytest.mark.django_db
    def test_the_three_on_hold_states_are_built_in_and_only_reorderable(self, session_client, workspace):
        session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/", {"name": "Hold", "identifier": "HLD"}, format="json"
        )
        project = Project.objects.get(name="Hold")
        states = f"/api/workspaces/{workspace.slug}/projects/{project.id}/states/"
        parked = State.objects.get(project=project, name="Parked")
        assert dict(State.objects.filter(project=project, group="on_hold").values_list("name", "system_key")) == {
            "Internal On Hold": "internal_on_hold",
            "3rd Party On Hold": "third_party_on_hold",
            "Parked": "parked",
        }

        for change in ({"name": "Waiting"}, {"color": "#000000"}, {"group": "started"}, {"description": "x"}):
            assert session_client.patch(f"{states}{parked.id}/", change, format="json").status_code == 400
        assert session_client.delete(f"{states}{parked.id}/").status_code == 400
        # the API doesn't let anyone set or clear the key either
        session_client.patch(f"{states}{parked.id}/", {"sequence": 39000, "system_key": None}, format="json")
        parked.refresh_from_db()
        assert (parked.name, parked.group, parked.sequence, parked.system_key) == ("Parked", "on_hold", 39000, "parked")
        # moving it within its group sends its own group along, which is fine
        moved = session_client.patch(f"{states}{parked.id}/", {"group": "on_hold", "sequence": 43000}, format="json")
        assert moved.status_code == 200

        # every other state stays editable, including ones added to the On Hold group
        todo = State.objects.get(project=project, name="Todo")
        assert session_client.patch(f"{states}{todo.id}/", {"name": "To do"}, format="json").status_code == 200
        extra = session_client.post(states, {"name": "Waiting", "color": "#A855F7", "group": "on_hold"}, format="json")
        assert extra.data["system_key"] is None
        assert session_client.delete(f"{states}{extra.data['id']}/").status_code == 204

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

    StateAt166 = migrate([("db", "0166_on_hold_state_group")]).get_model("db", "State")._base_manager
    try:
        assert (
            set(StateAt166.filter(project_id=plain.id, group="on_hold").values_list("name", flat=True)) == ON_HOLD_NAMES
        )
        assert StateAt166.get(project_id=plain.id, name="Cancelled").group == "cancelled"
        assert set(StateAt166.filter(project_id=parked.id, group="on_hold").values_list("name", flat=True)) == {
            "Internal On Hold",
            "3rd Party On Hold",
        }
        assert StateAt166.get(project_id=parked.id, name="parked").group == "started"

        # 0168 makes the three built in, and only them
        StateAt168 = migrate([("db", "0168_state_system_key")]).get_model("db", "State")._base_manager
        assert dict(StateAt168.filter(project_id=plain.id, group="on_hold").values_list("name", "system_key")) == {
            "Internal On Hold": "internal_on_hold",
            "3rd Party On Hold": "third_party_on_hold",
            "Parked": "parked",
        }
        assert StateAt168.get(project_id=parked.id, name="parked").system_key is None
        assert StateAt168.get(project_id=plain.id, name="Cancelled").system_key is None
    finally:
        migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
