"""The work item permissions grid per teamspace: own vs others' work items, and that old levels behave as before."""

from itertools import product
from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    IssueAssignee,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)
from plane.utils.permissions.work_items import PERMISSION_KEYS, PRESETS, team_permissions, work_item_permissions


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.issue.base.issue_activity.delay"),
        mock.patch("plane.app.views.issue.base.model_activity.delay"),
    ):
        yield


def make_member(workspace, prefix, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def state(project):
    return State.objects.create(name="Todo", project=project, group="unstarted", default=True)


def join(project, user, team, role=15):
    ProjectMember.objects.create(project=project, member=user, role=role)
    GlobalTeamMember.objects.create(workspace=project.workspace, team=team, member=user)
    return user


def work_item(project, state, creator=None, name="Task"):
    issue = Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state)
    if creator is not None:
        Issue.objects.filter(pk=issue.pk).update(created_by=creator)
    return issue


def grid(**allowed):
    return {key: bool(allowed.get(key)) for key in PERMISSION_KEYS}


def url(project, pk=None):
    base = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/"
    return f"{base}{pk}/" if pk else base


@pytest.mark.contract
class TestOldLevelsBehaveAsBefore:
    """A teamspace saved before the grid allows exactly what its level allowed."""

    @pytest.mark.django_db
    @pytest.mark.parametrize("can_create,can_move", list(product([True, False], repeat=2)))
    def test_each_old_level_reads_as_the_same_rules(self, workspace, can_create, can_move):
        team = GlobalTeam.objects.create(
            workspace=workspace,
            name=f"T{can_create}{can_move}",
            can_create_work_items=can_create,
            can_move_work_items=can_move,
        )
        rules = team_permissions(team)
        # before the grid: creating meant creating and editing any work item and deleting your own (project admins any)
        assert rules["create"] is can_create
        assert rules["edit_own"] is can_create and rules["edit_others"] is can_create
        assert rules["delete_own"] is can_create and rules["delete_others"] is False
        # moving: whoever could create, or whose teamspace allowed moving
        assert rules["move_own"] is (can_create or can_move) and rules["move_others"] is (can_create or can_move)
        assert rules["view_own"] and rules["view_others"]

    @pytest.mark.django_db
    def test_no_teamspace_and_no_default_is_the_old_create_and_edit(self, workspace):
        person = make_member(workspace, "loner")
        assert work_item_permissions(person, workspace_id=workspace.id) == PRESETS["full"]

    @pytest.mark.django_db
    def test_admins_can_do_everything(self, workspace, create_user):
        assert all(work_item_permissions(create_user, workspace_id=workspace.id).values())

    @pytest.mark.django_db
    def test_a_member_still_cannot_delete_others_work_items(self, workspace, project, state, create_user):
        builders = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        builder = join(project, make_member(workspace, "builder"), builders)
        theirs = work_item(project, state, creator=create_user)
        mine = work_item(project, state, creator=builder)

        assert client_for(builder).delete(url(project, theirs.id)).status_code == 403
        assert client_for(builder).delete(url(project, mine.id)).status_code == 204
        assert Issue.objects.filter(pk=theirs.pk).exists()


@pytest.mark.contract
class TestTheGrid:
    def team(self, workspace, name, **allowed):
        return GlobalTeam.objects.create(workspace=workspace, name=name, work_item_permissions=grid(**allowed))

    @pytest.mark.django_db
    def test_create_and_edit_without_delete(self, workspace, project, state, create_user):
        writers = GlobalTeam.objects.create(
            workspace=workspace, name="Writers", work_item_permissions=PRESETS["no_delete"]
        )
        writer_user = join(project, make_member(workspace, "writer"), writers, role=20)
        writer = client_for(writer_user)

        created = writer.post(url(project), {"name": "Mine"}, format="json")
        assert created.status_code == 201
        mine = created.data["id"]
        assert writer.patch(url(project, mine), {"name": "Renamed"}, format="json").status_code == 204
        refused = writer.delete(url(project, mine))
        assert refused.status_code == 403 and "delete" in refused.data["error"]
        # a project admin in that teamspace can't bulk delete either
        bulk = writer.delete(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/bulk-delete-issues/",
            {"issue_ids": [mine]},
            format="json",
        )
        assert bulk.status_code == 403
        assert Issue.objects.filter(pk=mine).exists()

    @pytest.mark.django_db
    def test_own_means_created_by_or_assigned_to_them(self, workspace, project, state, create_user):
        team = self.team(workspace, "Own only", create=True, edit_own=True, move_own=True)
        person = join(project, make_member(workspace, "dev"), team)
        client = client_for(person)
        created = work_item(project, state, creator=person, name="Created")
        assigned = work_item(project, state, creator=create_user, name="Assigned")
        IssueAssignee.objects.create(issue=assigned, assignee=person, project=project, workspace=workspace)
        others = work_item(project, state, creator=create_user, name="Others")
        done = State.objects.create(name="Done", project=project, group="completed")

        for issue in (created, assigned):
            assert client.patch(url(project, issue.id), {"name": "Edited"}, format="json").status_code == 204
            assert client.patch(url(project, issue.id), {"state_id": str(done.id)}, format="json").status_code == 204
        edit = client.patch(url(project, others.id), {"name": "Edited"}, format="json")
        assert edit.status_code == 403 and "others" in edit.data["error"]
        move = client.patch(url(project, others.id), {"state_id": str(done.id)}, format="json")
        assert move.status_code == 403 and "others" in move.data["error"]
        others.refresh_from_db()
        assert others.name == "Others" and others.state_id == state.id

    @pytest.mark.django_db
    def test_move_others_without_editing_them(self, workspace, project, state, create_user):
        team = self.team(workspace, "Movers", edit_own=True, move_own=True, move_others=True)
        client = client_for(join(project, make_member(workspace, "mover"), team))
        others = work_item(project, state, creator=create_user)
        done = State.objects.create(name="Done", project=project, group="completed")

        assert client.patch(url(project, others.id), {"state_id": str(done.id)}, format="json").status_code == 204
        assert client.patch(url(project, others.id), {"name": "x"}, format="json").status_code == 403
        assert client.post(url(project), {"name": "New"}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_delete_others_lets_members_delete_them(self, workspace, project, state, create_user):
        team = self.team(workspace, "Cleaners", delete_own=True, delete_others=True)
        client = client_for(join(project, make_member(workspace, "cleaner"), team))
        others = work_item(project, state, creator=create_user)

        assert client.delete(url(project, others.id)).status_code == 204
        assert not Issue.objects.filter(pk=others.pk).exists()

    @pytest.mark.django_db
    def test_any_of_their_teamspaces_allows_it(self, workspace, project, state):
        # someone in two teamspaces (only possible through data from before the one-teamspace rule) gets either's boxes
        person = make_member(workspace, "both")
        first = self.team(workspace, "A", edit_own=True)
        second = self.team(workspace, "B", move_others=True)
        GlobalTeamMember.objects.create(workspace=workspace, team=first, member=person)
        GlobalTeamMember.objects.create(workspace=workspace, team=second, member=person)
        rules = work_item_permissions(person, workspace_id=workspace.id)
        assert rules["edit_own"] and rules["move_others"] and not rules["create"]


@pytest.mark.contract
class TestPropertyBoxes:
    @pytest.mark.django_db
    def test_a_property_box_narrows_its_group(self, workspace, project, state, create_user):
        rules = grid(create=True, edit_own=True, edit_others=True, move_own=True, move_others=True)
        rules["fields"] = {"priority": {"own": False, "others": False}, "state": {"own": True, "others": False}}
        team = GlobalTeam.objects.create(workspace=workspace, name="Narrow", work_item_permissions=rules)
        client = client_for(join(project, make_member(workspace, "dev"), team))
        others = work_item(project, state, creator=create_user)
        done = State.objects.create(name="Done", project=project, group="completed")

        assert client.patch(url(project, others.id), {"name": "Renamed"}, format="json").status_code == 204
        refused = client.patch(url(project, others.id), {"priority": "high"}, format="json")
        assert refused.status_code == 403 and "priority" in refused.data["error"]
        moved = client.patch(url(project, others.id), {"state_id": str(done.id)}, format="json")
        assert moved.status_code == 403 and "state" in moved.data["error"]
        # assignees still follow the Move group
        assert client.patch(url(project, others.id), {"assignee_ids": []}, format="json").status_code == 204
        # mixed with an allowed change, the whole update is refused
        assert client.patch(url(project, others.id), {"name": "x", "priority": "low"}, format="json").status_code == 403
        others.refresh_from_db()
        assert others.priority == "none" and others.name == "Renamed"

    @pytest.mark.django_db
    def test_properties_round_trip_through_the_api(self, workspace, session_client):
        rules = grid(create=True, edit_own=True, move_own=True)
        rules["fields"] = {"labels": {"own": False, "others": False}}
        created = session_client.post(
            f"/api/workspaces/{workspace.slug}/global-teams/",
            {"name": "Props", "work_item_permissions": rules},
            format="json",
        )
        assert created.status_code == 201, created.data
        saved = next(item for item in created.data["teams"] if item["name"] == "Props")["work_item_permissions"]
        assert saved["fields"]["labels"] == {"own": False, "others": False}
        # a property never set follows its group
        assert saved["fields"]["priority"] == {"own": True, "others": False}
        assert saved["fields"]["state"] == {"own": True, "others": False}
        bad = dict(rules, fields={"colour": {"own": True}})
        assert (
            session_client.post(
                f"/api/workspaces/{workspace.slug}/global-teams/",
                {"name": "Bad", "work_item_permissions": bad},
                format="json",
            ).status_code
            == 400
        )


@pytest.mark.contract
class TestSavingTheGrid:
    def teams_url(self, workspace, team_id=None):
        base = f"/api/workspaces/{workspace.slug}/global-teams/"
        return f"{base}{team_id}/" if team_id else base

    @pytest.mark.django_db
    def test_saving_a_grid_keeps_the_old_flags_in_step(self, workspace, session_client):
        created = session_client.post(
            self.teams_url(workspace),
            {"name": "QA", "work_item_permissions": grid(move_own=True, edit_own=True)},
            format="json",
        )
        assert created.status_code == 201, created.data
        team = next(item for item in created.data["teams"] if item["name"] == "QA")
        assert team["can_create_work_items"] is False and team["can_move_work_items"] is True
        # viewing can't be switched off yet
        assert team["work_item_permissions"]["view_others"] is True
        assert team["work_item_permissions"]["edit_own"] is True and team["work_item_permissions"]["create"] is False

    @pytest.mark.django_db
    def test_an_old_client_setting_a_level_replaces_the_grid(self, workspace, session_client):
        team = GlobalTeam.objects.create(workspace=workspace, name="QA", work_item_permissions=PRESETS["no_delete"])
        saved = session_client.patch(
            self.teams_url(workspace, team.id),
            {"can_create_work_items": False, "can_move_work_items": False},
            format="json",
        )
        assert saved.status_code == 200
        team.refresh_from_db()
        assert team.work_item_permissions is None
        assert team_permissions(team) == PRESETS["view"]

    @pytest.mark.django_db
    def test_a_bad_grid_is_refused(self, workspace, session_client):
        for bad in ({"fly": True}, {"create": "yes"}, ["create"]):
            refused = session_client.post(
                self.teams_url(workspace), {"name": "Bad", "work_item_permissions": bad}, format="json"
            )
            assert refused.status_code == 400

    @pytest.mark.django_db
    def test_the_web_app_is_told_the_grid(self, workspace, project):
        team = GlobalTeam.objects.create(
            workspace=workspace, name="Writers", work_item_permissions=PRESETS["no_delete"]
        )
        person = join(project, make_member(workspace, "writer"), team)
        data = client_for(person).get(f"/api/workspaces/{workspace.slug}/permissions/me/").data
        assert data["work_item_permissions"] == PRESETS["no_delete"]
        assert data["can_create_work_items"] is True
