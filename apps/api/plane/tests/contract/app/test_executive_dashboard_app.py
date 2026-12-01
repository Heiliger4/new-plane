"""Contract tests for the Executive Dashboard and its "View Executive Dashboard" feature permission."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.utils.project_roles import set_project_people, set_team_leads
from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueRelation,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    GlobalTeam,
    WorkspaceMember,
    WorkspaceRole,
)
from plane.utils.permissions.access import ensure_roles, has_permission

PERMISSION = "dashboard.view_executive"


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.db.mixins.soft_delete_related_objects.delay"):
        yield


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def url(workspace, path):
    return f"/api/workspaces/{workspace.slug}/{path}"


def grant(workspace, role_key, permissions):
    ensure_roles(workspace.id)
    WorkspaceRole.objects.filter(workspace=workspace, key=role_key).update(permissions=permissions)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Wallet", identifier="WAL", workspace=workspace, created_by=create_user, teamspace_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(db, project):
    return {
        group: State.objects.create(name=group.title(), project=project, workspace=project.workspace, group=group)
        for group in ["backlog", "unstarted", "started", "completed", "cancelled"]
    }


@pytest.fixture
def people(db, workspace, project):
    result = {}
    for key in ("lead", "dev", "qa", "viewer"):
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        if key != "viewer":
            ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
        result[key] = user
    return result


def make_item(project, state, assignees=(), **kwargs):
    item = Issue.objects.create(name=kwargs.pop("name", "Item"), project=project, state=state, **kwargs)
    for user in assignees:
        IssueAssignee.objects.create(issue=item, assignee=user, project=project)
    return item


def make_cycle(project, name, start_offset, end_offset):
    now = timezone.now()
    return Cycle.objects.create(
        name=name,
        project=project,
        start_date=now + timedelta(days=start_offset),
        end_date=now + timedelta(days=end_offset),
        owned_by=project.workspace.owner,
    )


@pytest.mark.contract
class TestDashboardPermission:
    @pytest.mark.django_db
    def test_permission_is_a_configurable_checkbox(self, session_client, workspace):
        data = session_client.get(url(workspace, "roles/")).data
        assert PERMISSION in [item["key"] for item in data["permissions"]]
        roles = {role["key"]: role for role in data["roles"]}
        # admins have every permission; nobody else has it until it is ticked
        assert PERMISSION in roles["admin"]["permissions"]
        assert PERMISSION not in roles["member"]["permissions"]
        response = session_client.patch(
            url(workspace, f"roles/{roles['member']['id']}/"), {"permissions": [PERMISSION]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert PERMISSION in response.data["permissions"]

    @pytest.mark.django_db
    def test_custom_roles_on_any_base_role_can_hold_it(self, session_client, workspace):
        for base_role in (20, 15, 5):
            response = session_client.post(
                url(workspace, "roles/"),
                {"name": f"Exec {base_role}", "base_role": base_role, "permissions": [PERMISSION]},
                format="json",
            )
            assert response.status_code == status.HTTP_201_CREATED
            assert PERMISSION in response.data["permissions"]

    @pytest.mark.django_db
    def test_my_permissions_follow_the_role(self, workspace, people):
        client = client_for(people["dev"])
        assert PERMISSION not in client.get(url(workspace, "permissions/me/")).data["permissions"]
        grant(workspace, "member", [PERMISSION])
        assert PERMISSION in client.get(url(workspace, "permissions/me/")).data["permissions"]

    @pytest.mark.django_db
    def test_guest_based_role_with_the_permission(self, workspace):
        guest = make_user("guest")
        role = WorkspaceRole.objects.create(
            workspace=workspace, key="exec_guest", name="Exec guest", base_role=5, permissions=[PERMISSION]
        )
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5, custom_role=role)
        assert has_permission(guest, PERMISSION, workspace_id=workspace.id)
        assert client_for(guest).get(url(workspace, "dashboard/projects/")).status_code == status.HTTP_200_OK


@pytest.mark.contract
class TestDashboardAccess:
    @pytest.mark.django_db
    def test_without_the_permission_every_endpoint_is_refused(self, workspace, project, people):
        client = client_for(people["dev"])
        team = ProjectTeam.objects.create(project=project, name="Core")
        cycle = make_cycle(project, "S1", -1, 5)
        for path in (
            "dashboard/projects/",
            f"dashboard/projects/{project.id}/",
            f"dashboard/projects/{project.id}/sprints/{cycle.id}/",
            "dashboard/teamspaces/",
            f"dashboard/teamspaces/{team.id}/",
            f"dashboard/teamspaces/{team.id}/sprints/{cycle.id}/workload/",
            f"dashboard/teamspaces/{team.id}/sprints/{cycle.id}/workload/{people['dev'].id}/items/",
            "dashboard/overdue/",
            "dashboard/on-hold/",
            f"dashboard/people/{people['dev'].id}/items/",
        ):
            assert client.get(url(workspace, path)).status_code == status.HTTP_403_FORBIDDEN, path

    @pytest.mark.django_db
    def test_permission_does_not_widen_data_access(self, workspace, project, people, create_user):
        grant(workspace, "member", [PERMISSION])
        other = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, created_by=create_user)
        client = client_for(people["dev"])
        ids = [item["id"] for item in client.get(url(workspace, "dashboard/projects/")).data["projects"]]
        assert ids == [str(project.id)]
        assert client.get(url(workspace, f"dashboard/projects/{other.id}/")).status_code == 404
        # a workspace member outside the project sees nothing
        assert client_for(people["viewer"]).get(url(workspace, "dashboard/projects/")).data["projects"] == []

    @pytest.mark.django_db
    def test_guests_only_see_projects_open_to_guests(self, workspace, project):
        guest = make_user("guest")
        role = WorkspaceRole.objects.create(
            workspace=workspace, key="exec_guest", name="Exec guest", base_role=5, permissions=[PERMISSION]
        )
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5, custom_role=role)
        ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
        client = client_for(guest)
        assert client.get(url(workspace, "dashboard/projects/")).data["projects"] == []
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)
        assert len(client.get(url(workspace, "dashboard/projects/")).data["projects"]) == 1
        # guests never see teamspaces
        ProjectTeam.objects.create(project=project, name="Core")
        assert client.get(url(workspace, "dashboard/teamspaces/")).data["teamspaces"] == []


@pytest.mark.contract
class TestDashboardFigures:
    @pytest.mark.django_db
    def test_project_card_stats_and_status(self, session_client, workspace, project, states, people):
        yesterday = timezone.localdate() - timedelta(days=1)
        done = make_item(project, states["completed"], [people["dev"]])
        late = make_item(project, states["started"], [people["dev"]], target_date=yesterday)
        blocked = make_item(project, states["unstarted"], [people["qa"]])
        IssueRelation.objects.create(issue=blocked, related_issue=late, relation_type="blocked_by", project=project)
        make_item(project, states["cancelled"])
        sprint = make_cycle(project, "Sprint 1", -2, 5)
        for item in (done, late):
            CycleIssue.objects.create(cycle=sprint, issue=item, project=project)
        module = Module.objects.create(name="Payments", project=project, status="in-progress")
        ModuleIssue.objects.create(module=module, issue=done, project=project)
        ModuleIssue.objects.create(module=module, issue=blocked, project=project)

        card = session_client.get(url(workspace, "dashboard/projects/")).data["projects"][0]
        stats = card["stats"]
        # cancelled work is reported apart and left out of the total
        assert (stats["total"], stats["completed"], stats["cancelled"]) == (3, 1, 1)
        assert stats["overdue"] == 1 and stats["blocked"] == 1
        assert stats["completion"] == pytest.approx(33.3)
        # risk is reported as overdue / blocked counts, not as the status
        assert card["status"] == "in_progress"
        assert card["sprints_delivered"] == {"completed": 0, "total": 1}
        # nothing finished yet, so there is no velocity to compare
        assert card["delivery"] == {"velocity": None, "average_sprint_completion": None, "finished_sprints": 0}
        assert card["people_count"] == 4  # the admin plus lead, dev and qa
        assert card["current_sprint"]["name"] == "Sprint 1"
        assert card["current_sprint"]["stats"]["completion"] == 50.0
        assert card["modules"][0]["stats"]["total"] == 2

        detail = session_client.get(url(workspace, f"dashboard/projects/{project.id}/")).data
        assert detail["sprints"][0]["stats"]["in_progress"] == 1
        sprint_detail = session_client.get(url(workspace, f"dashboard/projects/{project.id}/sprints/{sprint.id}/")).data
        assert [item["id"] for item in sprint_detail["overdue_items"]] == [str(late.id)]

    @pytest.mark.django_db
    def test_project_unassigned_count(self, session_client, workspace, project, states, people):
        # counted: open, completed and archived items with nobody on them, and one whose assignee was removed
        open_item = make_item(project, states["unstarted"])
        done_item = make_item(project, states["completed"])
        archived_item = make_item(project, states["started"], archived_at=timezone.now())
        unassigned_later = make_item(project, states["started"], [people["dev"]])
        IssueAssignee.objects.filter(issue=unassigned_later).update(deleted_at=timezone.now())
        # not counted: assigned, cancelled, drafts, deleted and triage items
        make_item(project, states["started"], [people["qa"]])
        make_item(project, states["cancelled"])
        make_item(project, states["backlog"], is_draft=True)
        deleted = make_item(project, states["backlog"])
        Issue.objects.filter(pk=deleted.pk).update(deleted_at=timezone.now())
        triage = State.objects.create(name="Triage", project=project, workspace=workspace, group="triage")
        make_item(project, triage)

        detail = session_client.get(url(workspace, f"dashboard/projects/{project.id}/")).data
        assert detail["unassigned"] == 4
        assert detail["stats"]["total"] == 5
        # the card's items: the same ones, oldest first
        listed = session_client.get(url(workspace, f"dashboard/projects/{project.id}/items/?kind=unassigned")).data
        assert listed["total"] == 4
        assert [item["id"] for item in listed["items"]] == [
            str(item.id) for item in (open_item, done_item, archived_item, unassigned_later)
        ]
        assert all(item["assignee_ids"] == [] for item in listed["items"])

    @pytest.mark.django_db
    def test_project_items_behind_each_card(self, session_client, workspace, project, states, people):
        yesterday = timezone.localdate() - timedelta(days=1)
        done = make_item(project, states["completed"], [people["dev"]])
        late = make_item(project, states["started"], [people["dev"], people["qa"]], target_date=yesterday)
        waiting = make_item(project, states["unstarted"])
        backlog = make_item(project, states["backlog"], [people["lead"]])
        IssueRelation.objects.create(issue=waiting, related_issue=late, relation_type="blocked_by", project=project)
        make_item(project, states["cancelled"])

        def items(kind):
            response = session_client.get(url(workspace, f"dashboard/projects/{project.id}/items/?kind={kind}"))
            assert response.status_code == status.HTTP_200_OK
            return response.data

        detail = session_client.get(url(workspace, f"dashboard/projects/{project.id}/")).data
        # every card's list matches its number
        for kind in ("completed", "in_progress", "not_started", "overdue", "blocked", "unassigned"):
            expected = detail["unassigned"] if kind == "unassigned" else detail["stats"][kind]
            assert items(kind)["total"] == expected == len(items(kind)["items"])
        assert [item["id"] for item in items("not_started")["items"]] == [str(waiting.id), str(backlog.id)]
        assert [item["id"] for item in items("blocked")["items"]] == [str(waiting.id)]
        overdue = items("overdue")["items"]
        assert [item["id"] for item in overdue] == [str(late.id)]
        assert sorted(overdue[0]["assignee_ids"]) == sorted([str(people["dev"].id), str(people["qa"].id)])
        assert [item["id"] for item in items("completed")["items"]] == [str(done.id)]

    @pytest.mark.django_db
    def test_project_items_needs_a_known_kind_and_a_visible_project(self, session_client, workspace, project, people):
        response = session_client.get(url(workspace, f"dashboard/projects/{project.id}/items/?kind=everything"))
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        grant(workspace, "member", [PERMISSION])
        # a member with the permission but not in the project gets nothing
        outsider = client_for(people["viewer"])
        response = outsider.get(url(workspace, f"dashboard/projects/{project.id}/items/?kind=completed"))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_empty_projects_report_no_data_not_zero(self, session_client, workspace, project):
        card = session_client.get(url(workspace, "dashboard/projects/")).data["projects"][0]
        assert card["stats"]["completion"] is None and card["status"] == "not_started"
        detail = session_client.get(url(workspace, f"dashboard/projects/{project.id}/")).data
        assert detail["unassigned"] == 0


@pytest.mark.contract
class TestSprintWorkload:
    @pytest.mark.django_db
    def test_each_person_in_the_selected_sprint(self, session_client, workspace, project, states, people):
        team = ProjectTeam.objects.create(project=project, name="Core", lead=people["lead"])
        for key in ("lead", "dev", "qa"):
            ProjectTeamMember.objects.create(team=team, member=people[key], project=project)
        sprint_1 = make_cycle(project, "Sprint 1", -10, -1)
        sprint_2 = make_cycle(project, "Sprint 2", 0, 10)

        # dev: 10 items in sprint 1, 8 completed
        for index in range(10):
            item = make_item(project, states["completed" if index < 8 else "started"], [people["dev"]])
            CycleIssue.objects.create(cycle=sprint_1, issue=item, project=project)
        # an item shared by dev and qa counts once for each person
        shared = make_item(project, states["unstarted"], [people["dev"], people["qa"]])
        CycleIssue.objects.create(cycle=sprint_2, issue=shared, project=project)
        # cancelled work is not workload
        cancelled = make_item(project, states["cancelled"], [people["qa"]])
        CycleIssue.objects.create(cycle=sprint_1, issue=cancelled, project=project)

        path = f"dashboard/teamspaces/{team.id}/sprints/{sprint_1.id}/workload/"
        rows = {row["member_id"]: row for row in session_client.get(url(workspace, path)).data["members"]}
        assert (rows[str(people["dev"].id)]["assigned"], rows[str(people["dev"].id)]["completed"]) == (10, 8)
        assert rows[str(people["dev"].id)]["completion"] == 80.0
        assert rows[str(people["qa"].id)]["assigned"] == 0
        assert rows[str(people["qa"].id)]["completion"] is None
        assert rows[str(people["lead"].id)]["is_lead"] is True
        # the dev's whole load across projects is shown next to the sprint numbers
        assert rows[str(people["dev"].id)]["all_projects"]["total"] == 11
        assert rows[str(people["dev"].id)]["all_projects"]["open"] == 3

        # switching sprints changes the numbers
        path = f"dashboard/teamspaces/{team.id}/sprints/{sprint_2.id}/workload/"
        data = session_client.get(url(workspace, path)).data
        rows = {row["member_id"]: row for row in data["members"]}
        assert rows[str(people["dev"].id)]["assigned"] == 1 and rows[str(people["qa"].id)]["assigned"] == 1
        # but the shared item is counted once for the team
        assert data["team_stats"]["total"] == 1

        detail = session_client.get(url(workspace, f"dashboard/teamspaces/{team.id}/")).data
        assert detail["default_sprint_id"] == str(sprint_2.id)
        assert {item["id"] for item in detail["sprints"]} == {str(sprint_1.id), str(sprint_2.id)}

    @pytest.mark.django_db
    def test_a_members_items_match_their_workload_row(self, session_client, workspace, project, states, people):
        team = ProjectTeam.objects.create(project=project, name="Core", lead=people["lead"])
        for key in ("lead", "dev"):
            ProjectTeamMember.objects.create(team=team, member=people[key], project=project)
        sprint = make_cycle(project, "Sprint 1", -3, 7)
        other_sprint = make_cycle(project, "Sprint 0", -20, -10)
        yesterday = timezone.localdate() - timedelta(days=1)

        done = make_item(project, states["completed"], [people["dev"]], name="Done")
        late = make_item(project, states["started"], [people["dev"]], name="Late", target_date=yesterday)
        cancelled = make_item(project, states["cancelled"], [people["dev"]], name="Cancelled")
        someone_else = make_item(project, states["started"], [people["lead"]], name="Lead's")
        for item in (done, late, cancelled, someone_else):
            CycleIssue.objects.create(cycle=sprint, issue=item, project=project)
        elsewhere = make_item(project, states["started"], [people["dev"]], name="Other sprint")
        CycleIssue.objects.create(cycle=other_sprint, issue=elsewhere, project=project)

        base = f"dashboard/teamspaces/{team.id}/sprints/{sprint.id}/workload/"
        items = session_client.get(url(workspace, f"{base}{people['dev'].id}/items/")).data["items"]
        # the same items the row counts: in this sprint, assigned to them, cancelled left out; open work first
        assert [item["name"] for item in items] == ["Late", "Done"]
        assert items[0]["is_overdue"] is True and items[1]["is_overdue"] is False
        assert items[0]["identifier"] == f"WAL-{late.sequence_id}"
        row = next(
            r
            for r in session_client.get(url(workspace, base)).data["members"]
            if r["member_id"] == str(people["dev"].id)
        )
        assert row["assigned"] == len(items)

        # someone outside the teamspace is not listed
        response = session_client.get(url(workspace, f"{base}{people['qa'].id}/items/"))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_sprint_from_another_project_is_refused(self, session_client, workspace, project, create_user):
        team = ProjectTeam.objects.create(project=project, name="Core")
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace, created_by=create_user)
        foreign = make_cycle(other, "Elsewhere", 0, 3)
        path = f"dashboard/teamspaces/{team.id}/sprints/{foreign.id}/workload/"
        assert session_client.get(url(workspace, path)).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.contract
class TestPeopleAcrossProjects:
    @pytest.mark.django_db
    def test_a_person_on_two_projects_shows_both(self, session_client, workspace, project, states, people, create_user):
        second = Project.objects.create(name="Payments", identifier="PAY", workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=second, member=create_user, role=20, is_active=True)
        done = State.objects.create(name="Done", project=second, workspace=workspace, group="completed")
        make_item(project, states["started"], [people["dev"]])
        make_item(second, done, [people["dev"]])
        make_item(second, done, [people["dev"]])
        team = ProjectTeam.objects.create(project=project, name="Core", lead=people["dev"])
        ProjectTeamMember.objects.create(team=team, member=people["dev"], project=project)

        people_rows = session_client.get(url(workspace, "dashboard/people/")).data["people"]
        dev = next(row for row in people_rows if row["member_id"] == str(people["dev"].id))
        assert (dev["stats"]["total"], dev["stats"]["completed"]) == (3, 2)
        assert {item["project_name"]: item["stats"]["total"] for item in dev["projects"]} == {
            "Wallet": 1,
            "Payments": 2,
        }
        assert dev["teamspaces"] == [
            {"id": str(team.id), "name": "Core", "is_lead": True, "project_id": str(project.id)}
        ]

        teams = session_client.get(url(workspace, "dashboard/teamspaces/")).data["teamspaces"]
        assert teams[0]["members"][0]["is_lead"] is True and teams[0]["members"][0]["stats"]["total"] == 1

    @pytest.mark.django_db
    def test_idle_people_and_people_outside_projects_are_listed(
        self, session_client, workspace, project, states, people
    ):
        make_item(project, states["started"], [people["dev"]])
        rows = {row["member_id"]: row for row in session_client.get(url(workspace, "dashboard/people/")).data["people"]}
        # qa belongs to the project but has nothing assigned: idle, with the project listed empty
        qa = rows[str(people["qa"].id)]
        # the name comes with the row
        people["qa"].refresh_from_db()
        assert qa["display_name"] == people["qa"].display_name and qa["display_name"]
        assert qa["stats"]["total"] == 0
        assert [(item["project_name"], item["stats"]["total"]) for item in qa["projects"]] == [("Wallet", 0)]
        # viewer is in the workspace but in no project
        assert rows[str(people["viewer"].id)]["projects"] == []
        # most open work still comes first
        assert next(iter(rows)) == str(people["dev"].id)

    @pytest.mark.django_db
    def test_only_people_with_the_member_role_are_listed(
        self, session_client, workspace, project, states, people, create_user
    ):
        ensure_roles(workspace.id)
        roles = {role.key: role for role in WorkspaceRole.objects.filter(workspace=workspace)}
        managers = WorkspaceRole.objects.create(workspace=workspace, key="managers", name="Managers", base_role=15)
        others = {}
        for key, base_role, custom_role in [
            ("ceo", 20, roles["ceo"]),
            ("director", 20, roles["director"]),
            ("guest", 5, None),
            ("manager", 15, managers),
        ]:
            user = make_user(key)
            WorkspaceMember.objects.create(workspace=workspace, member=user, role=base_role, custom_role=custom_role)
            ProjectMember.objects.create(project=project, member=user, role=base_role, is_active=True)
            others[key] = user
        # assigned work doesn't bring someone without the Member role in either
        make_item(project, states["started"], [others["ceo"], create_user, people["dev"]])

        listed = {row["member_id"] for row in session_client.get(url(workspace, "dashboard/people/")).data["people"]}
        assert listed == {str(person.id) for person in people.values()}

    @pytest.mark.django_db
    def test_a_persons_work_items_open_first(self, session_client, workspace, project, states, people, create_user):
        today = timezone.localdate()
        dev = people["dev"]
        done = make_item(project, states["completed"], [dev], name="Done")
        later = make_item(project, states["started"], [dev], name="Later", target_date=today + timedelta(5))
        late = make_item(project, states["unstarted"], [dev], name="Late", target_date=today - timedelta(3))
        undated = make_item(project, states["backlog"], [dev], name="Undated")
        make_item(project, states["cancelled"], [dev], name="Cancelled")
        make_item(project, states["started"], [people["qa"]], name="Someone else's")
        secret = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, created_by=create_user)
        secret_state = State.objects.create(name="Todo", project=secret, workspace=workspace, group="unstarted")
        make_item(secret, secret_state, [dev], name="Hidden")

        items = session_client.get(url(workspace, f"dashboard/people/{dev.id}/items/")).data["items"]
        # open work first (overdue, then soonest due, then undated), done work last; cancelled and unseen left out
        assert [item["id"] for item in items] == [str(late.id), str(later.id), str(undated.id), str(done.id)]
        assert (items[0]["is_overdue"], items[0]["project_name"], items[0]["state_name"]) == (
            True,
            "Wallet",
            "Unstarted",
        )
        assert items[-1]["is_done"] is True and items[-1]["is_overdue"] is False
        assert session_client.get(url(workspace, f"dashboard/people/{uuid4()}/items/")).status_code == 404

    @pytest.mark.django_db
    def test_people_view_needs_the_permission_and_stays_in_scope(self, workspace, project, states, people, create_user):
        hidden = Project.objects.create(name="Hidden", identifier="HID", workspace=workspace, created_by=create_user)
        state = State.objects.create(name="Todo", project=hidden, workspace=workspace, group="unstarted")
        make_item(hidden, state, [people["dev"]])
        make_item(project, states["started"], [people["dev"]])
        client = client_for(people["qa"])
        assert client.get(url(workspace, "dashboard/people/")).status_code == status.HTTP_403_FORBIDDEN
        grant(workspace, "member", [PERMISSION])
        rows = client.get(url(workspace, "dashboard/people/")).data["people"]
        dev = next(row for row in rows if row["member_id"] == str(people["dev"].id))
        # qa isn't in the Hidden project, so its work is not counted for them
        assert [item["project_name"] for item in dev["projects"]] == ["Wallet"]


@pytest.mark.contract
class TestCrossProjectFigures:
    @pytest.mark.django_db
    def test_velocity_and_average_sprint_completion(self, session_client, workspace, project, states, people):
        done_sprint = make_cycle(project, "Done 1", -20, -10)
        half_sprint = make_cycle(project, "Done 2", -9, -1)
        for index in range(4):
            item = make_item(project, states["completed"], [people["dev"]])
            CycleIssue.objects.create(cycle=done_sprint, issue=item, project=project)
        for index in range(4):
            item = make_item(project, states["completed" if index < 2 else "started"], [people["dev"]])
            CycleIssue.objects.create(cycle=half_sprint, issue=item, project=project)
        ProjectTeam.objects.create(project=project, name="Core")

        card = session_client.get(url(workspace, "dashboard/projects/")).data["projects"][0]
        # (4 + 2) completed over 2 finished sprints; (100% + 50%) / 2
        assert card["delivery"] == {"velocity": 3.0, "average_sprint_completion": 75.0, "finished_sprints": 2}
        assert card["teamspace_count"] == 1
        # finished sprints, oldest first, for the delivery trend
        assert [sprint["name"] for sprint in card["recent_sprints"]] == ["Done 1", "Done 2"]


def on_hold_states(project):
    """The three built-in On Hold states, as every project has them, plus one a project admin added."""
    states = {
        key: State.objects.create(
            name=name, project=project, workspace=project.workspace, group="on_hold", system_key=key, color=color
        )
        for key, name, color in [
            ("internal_on_hold", "Internal On Hold", "#A855F7"),
            ("third_party_on_hold", "3rd Party On Hold", "#8B5CF6"),
            ("parked", "Parked", "#7C6FA0"),
        ]
    }
    states["custom"] = State.objects.create(
        name="Waiting on legal", project=project, workspace=project.workspace, group="on_hold"
    )
    return states


@pytest.mark.contract
class TestSummaryCards:
    @pytest.mark.django_db
    def test_projects_card_counts_the_workspace_teamspaces(self, session_client, workspace, project):
        GlobalTeam.objects.create(workspace=workspace, name="Frontend")
        GlobalTeam.objects.create(workspace=workspace, name="Backend")
        assert session_client.get(url(workspace, "dashboard/projects/")).data["teamspace_count"] == 2

    @pytest.mark.django_db
    def test_overdue_items_by_project_with_age_modules_assignees_and_state(
        self, session_client, workspace, project, states, people, create_user
    ):
        today = timezone.localdate()
        late_3 = make_item(project, states["started"], [people["dev"], people["qa"]], target_date=today - timedelta(3))
        late_10 = make_item(project, states["backlog"], target_date=today - timedelta(10))
        late_45 = make_item(project, states["unstarted"], [people["dev"]], target_date=today - timedelta(45))
        # not overdue: due today, done, cancelled, or no due date
        make_item(project, states["started"], target_date=today)
        make_item(project, states["completed"], target_date=today - timedelta(5))
        make_item(project, states["cancelled"], target_date=today - timedelta(5))
        make_item(project, states["started"])
        module = Module.objects.create(name="Payments", project=project)
        ModuleIssue.objects.create(module=module, issue=late_3, project=project)
        # a project the viewer isn't in stays out
        secret = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, created_by=create_user)
        secret_state = State.objects.create(name="Todo", project=secret, workspace=workspace, group="unstarted")
        make_item(secret, secret_state, target_date=today - timedelta(5))

        data = session_client.get(url(workspace, "dashboard/overdue/")).data
        assert data["total"] == 3
        assert data["buckets"] == {"under_week": 1, "weeks": 1, "over_month": 1}
        [row] = data["projects"]
        assert (row["id"], row["total"]) == (str(project.id), 3)
        # most overdue first
        assert [item["id"] for item in row["items"]] == [str(late_45.id), str(late_10.id), str(late_3.id)]
        first = row["items"][-1]
        assert first["days_overdue"] == 3
        assert first["modules"] == [{"id": str(module.id), "name": "Payments"}]
        assert sorted(first["assignee_ids"]) == sorted([str(people["dev"].id), str(people["qa"].id)])
        assert (first["state_name"], first["state_group"]) == ("Started", "started")
        assert row["items"][1]["assignee_ids"] == [] and row["items"][1]["modules"] == []

    @pytest.mark.django_db
    def test_on_hold_items_by_project_in_the_three_built_in_states(
        self, session_client, workspace, project, states, people
    ):
        hold = on_hold_states(project)
        internal = [make_item(project, hold["internal_on_hold"], [people["dev"]]) for _ in range(2)]
        vendor = make_item(project, hold["third_party_on_hold"])
        # not counted: a state an admin added to the On Hold group, and work in other states
        make_item(project, hold["custom"])
        make_item(project, states["started"])
        empty = Project.objects.create(name="Quiet", identifier="QUI", workspace=workspace)
        ProjectMember.objects.create(project=empty, member=project.created_by, role=20, is_active=True)
        on_hold_states(empty)

        data = session_client.get(url(workspace, "dashboard/on-hold/")).data
        assert data["total"] == 3
        assert data["counts"] == {"internal_on_hold": 2, "third_party_on_hold": 1, "parked": 0}
        # only projects with work on hold are listed
        [row] = data["projects"]
        assert (row["id"], row["total"]) == (str(project.id), 3)
        # always the three states, in order, even an empty one
        assert [(section["key"], section["name"]) for section in row["sections"]] == [
            ("internal_on_hold", "Internal On Hold"),
            ("third_party_on_hold", "3rd Party On Hold"),
            ("parked", "Parked"),
        ]
        assert [item["id"] for item in row["sections"][0]["items"]] == [str(item.id) for item in internal]
        assert row["sections"][0]["items"][0]["assignee_ids"] == [str(people["dev"].id)]
        assert [item["id"] for item in row["sections"][1]["items"]] == [str(vendor.id)]
        assert row["sections"][2]["items"] == []
        assert row["sections"][0]["color"] == "#A855F7"

    @pytest.mark.django_db
    def test_project_detail_lists_the_project_lead_and_dashboard_teamspace_leads(
        self, session_client, workspace, project, states, people
    ):
        set_project_people(project, "project_leads", [people["lead"], people["qa"]])
        on_dashboard = GlobalTeam.objects.create(
            workspace=workspace, name="Project Management", appear_on_dashboard=True
        )
        hidden = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        pm = ProjectTeam.objects.create(project=project, global_team=on_dashboard, name="Project Management")
        backend = ProjectTeam.objects.create(project=project, global_team=hidden, name="Backend")
        set_team_leads(backend, [people["qa"]])
        set_team_leads(pm, [people["dev"]])

        leads = session_client.get(url(workspace, f"dashboard/projects/{project.id}/")).data["leads"]
        # the project leads first (a role can hold several people), then only the teamspaces on the dashboard
        assert [(lead["key"], lead["title"], sorted(lead["member_ids"])) for lead in leads] == [
            ("project", "Project lead", sorted([str(people["lead"].id), str(people["qa"].id)])),
            (str(pm.id), "Project Management lead", [str(people["dev"].id)]),
        ]
        # a role with nobody in it is still listed
        set_team_leads(pm, [])
        set_project_people(project, "project_leads", [])
        leads = session_client.get(url(workspace, f"dashboard/projects/{project.id}/")).data["leads"]
        assert [lead["member_ids"] for lead in leads] == [[], []]


@pytest.mark.contract
class TestModuleTeamspaces:
    @pytest.mark.django_db
    def test_a_module_by_teamspace_with_each_teams_lead_and_overdue_work_items(
        self, session_client, workspace, project, states, people
    ):
        backend = ProjectTeam.objects.create(project=project, name="Backend")
        qa_team = ProjectTeam.objects.create(project=project, name="Quality Assurance")
        set_team_leads(backend, [people["lead"]])
        for team, user in ((backend, people["lead"]), (backend, people["dev"]), (qa_team, people["qa"])):
            ProjectTeamMember.objects.create(team=team, member=user, project=project, workspace=workspace)
        loner = make_user("loner")
        WorkspaceMember.objects.create(workspace=workspace, member=loner, role=15)
        today = timezone.localdate()
        late = make_item(
            project, states["started"], [people["dev"]], name="Callback", target_date=today - timedelta(days=3)
        )
        make_item(project, states["completed"], [people["dev"]], target_date=today - timedelta(days=5))
        # assigned across both teams: counted once in each
        shared = make_item(project, states["unstarted"], [people["dev"], people["qa"]], name="Shared")
        # nobody assigned: its creator's team answers for it
        orphan = make_item(project, states["unstarted"], name="Orphan", target_date=today - timedelta(days=1))
        Issue.objects.filter(pk=orphan.pk).update(created_by=people["qa"])
        stray = make_item(project, states["started"], [loner], name="Stray")
        module = Module.objects.create(name="Payments", project=project)
        for item in Issue.objects.filter(project=project):
            ModuleIssue.objects.create(module=module, issue=item, project=project)
        # not in the module
        make_item(project, states["started"], [people["qa"]], target_date=today - timedelta(days=9))

        response = session_client.get(url(workspace, f"dashboard/projects/{project.id}/modules/{module.id}/"))
        assert response.status_code == status.HTTP_200_OK
        rows = {row["name"]: row for row in response.data["teamspaces"]}
        # the team with the most overdue work first; "No teamspace" last
        assert [row["name"] for row in response.data["teamspaces"]] == ["Backend", "Quality Assurance", "No teamspace"]

        assert rows["Backend"]["lead_ids"] == [str(people["lead"].id)]
        assert {key: rows["Backend"]["stats"][key] for key in ("total", "completed", "in_progress", "overdue")} == {
            "total": 3,
            "completed": 1,
            "in_progress": 1,
            "overdue": 1,
        }
        backend_late = rows["Backend"]["overdue_items"]
        assert [item["id"] for item in backend_late] == [str(late.id)]
        assert backend_late[0]["assignee_ids"] == [str(people["dev"].id)]
        assert backend_late[0]["teamspace_names"] == ["Backend"]

        assert rows["Quality Assurance"]["lead_ids"] == []
        assert rows["Quality Assurance"]["stats"]["total"] == 2
        qa_late = rows["Quality Assurance"]["overdue_items"]
        assert [item["id"] for item in qa_late] == [str(orphan.id)]
        assert qa_late[0]["assignee_ids"] == [] and qa_late[0]["created_by_id"] == str(people["qa"].id)
        assert qa_late[0]["teamspace_names"] == ["Quality Assurance"]

        assert rows["No teamspace"]["id"] is None
        assert rows["No teamspace"]["stats"]["total"] == 1
        assert str(shared.id) not in {item["id"] for row in rows.values() for item in row["overdue_items"]}
        assert stray.id

    @pytest.mark.django_db
    def test_a_sprint_has_no_teamspace_rows(self, session_client, workspace, project, states, people):
        cycle = make_cycle(project, "Sprint 1", -1, 6)
        response = session_client.get(url(workspace, f"dashboard/projects/{project.id}/sprints/{cycle.id}/"))
        assert response.status_code == status.HTTP_200_OK
        assert "teamspaces" not in response.data


@pytest.mark.contract
class TestPortfolioOverview:
    @pytest.mark.django_db
    def test_projects_are_grouped_by_overdue_work_and_counted(
        self, session_client, workspace, project, states, people, create_user
    ):
        today = timezone.localdate()
        late = today - timedelta(days=3)
        # Wallet: under way with 3 overdue items -> off track
        make_item(project, states["started"], [people["dev"]])
        for _ in range(3):
            make_item(project, states["unstarted"], [people["dev"]], target_date=late)
        make_item(project, states["completed"], [people["dev"]])
        # Idle: nothing started -> not started
        idle = Project.objects.create(name="Idle", identifier="IDL", workspace=workspace)
        ProjectMember.objects.create(project=idle, member=create_user, role=20, is_active=True)
        make_item(idle, State.objects.create(name="Todo", project=idle, workspace=workspace, group="unstarted"))

        data = session_client.get(url(workspace, "dashboard/overview/")).data
        groups = {row["name"]: row["group"] for row in data["projects"]}
        assert groups["Wallet"] == "off_track" and groups["Idle"] == "not_started"
        assert data["counts"]["not_started"] == 1
        assert data["counts"]["off_track"] == 1 and data["counts"]["active"] >= 1
        assert data["work"]["completed"] == 1 and data["work"]["in_progress"] == 1
        assert data["overdue"]["total"] == 3 and data["overdue"]["buckets"]["under_week"] == 3
        # the developer has started work, so they're contributing now
        assert data["people"]["contributing"] >= 1
        assert set(data["waiting"]) == {"approvals", "invites"}

    @pytest.mark.django_db
    def test_teamspaces_list_their_people_and_leads(self, session_client, workspace, project, people):
        from plane.db.models import GlobalTeamMember

        backend = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        design = GlobalTeam.objects.create(workspace=workspace, name="Design")
        for key in ("dev", "lead"):
            GlobalTeamMember.objects.create(workspace=workspace, team=backend, member=people[key])
        team = ProjectTeam.objects.create(project=project, name="Backend", global_team=backend)
        team.leads.add(people["lead"])

        rows = {row["name"]: row for row in session_client.get(url(workspace, "dashboard/overview/")).data["teamspaces"]}
        assert (rows["Backend"]["people"], rows["Backend"]["leads"]) == (2, 1)
        assert (rows["Design"]["people"], rows["Design"]["leads"]) == (0, 0)
        assert rows["Backend"]["id"] == str(backend.id)

    @pytest.mark.django_db
    def test_it_needs_the_dashboard_permission(self, workspace, project, people):
        grant(workspace, "member", [])
        response = client_for(people["dev"]).get(url(workspace, "dashboard/overview/"))
        assert response.status_code == status.HTTP_403_FORBIDDEN
