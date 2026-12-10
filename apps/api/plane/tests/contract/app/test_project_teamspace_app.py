"""Contract tests for project-scoped teamspaces (docs/features/teamspace)."""

from datetime import timedelta
import uuid
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    CycleIssue,
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    IssueAssignee,
    IssueRelation,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamActivity,
    ProjectTeamMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def no_background_tasks():
    """Background tasks need a broker; their behaviour is not under test here."""
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.issue.base.recent_visited_task.delay"),
    ):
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


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Teamspace Project", identifier="TSP", workspace=workspace, created_by=create_user, teamspace_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def members(db, workspace, project):
    """Two non-admin project members, an outsider member, and a guest."""
    result = {}
    for key, role in [("alice", 15), ("bob", 15), ("carol", 15), ("guest", 5)]:
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
        result[key] = user
    return result


@pytest.fixture
def states(db, project):
    return {
        group: State.objects.create(name=group.title(), project=project, workspace=project.workspace, group=group)
        for group in ["backlog", "unstarted", "started", "completed", "cancelled"]
    }


def make_global_team(workspace, name, users):
    global_team = GlobalTeam.objects.create(workspace=workspace, name=name)
    for user in users:
        GlobalTeamMember.objects.create(workspace=workspace, team=global_team, member=user)
    return global_team


@pytest.fixture
def frontend(db, workspace, members):
    # one department per person: alice and bob are Frontend, carol is Backend
    return make_global_team(workspace, "Frontend", [members["alice"], members["bob"]])


@pytest.fixture
def backend(db, workspace, members):
    return make_global_team(workspace, "Backend", [members["carol"]])


@pytest.fixture
def team(db, project, members, create_user, frontend):
    team = ProjectTeam.objects.create(
        project=project, global_team=frontend, name="Frontend", lead=members["alice"], created_by=create_user
    )
    for user in (members["alice"], members["bob"]):
        ProjectTeamMember.objects.create(team=team, member=user, project=project)
    return team


def base_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/teams/"


def make_issue(project, state, assignees=(), **kwargs):
    issue = Issue.objects.create(name=kwargs.pop("name", "Item"), project=project, state=state, **kwargs)
    for assignee in assignees:
        IssueAssignee.objects.create(issue=issue, assignee=assignee, project=project)
    return issue


@pytest.mark.contract
class TestTeamspaceFeatureToggle:
    @pytest.mark.django_db
    def test_endpoints_refuse_when_feature_disabled(self, session_client, workspace, project):
        project.teamspace_view = False
        project.save()
        response = session_client.get(base_url(workspace, project))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_feature_cannot_be_turned_off_once_enabled(self, session_client, workspace, project):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/"
        response = session_client.patch(url, {"teamspace_view": False}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        project.refresh_from_db()
        assert project.teamspace_view is True

    @pytest.mark.django_db
    def test_feature_can_be_turned_on(self, session_client, workspace, project):
        project.teamspace_view = False
        project.save()
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/"
        with mock.patch("plane.app.views.project.base.model_activity.delay"):
            response = session_client.patch(url, {"teamspace_view": True}, format="json")
        assert response.status_code == status.HTTP_200_OK
        project.refresh_from_db()
        assert project.teamspace_view is True


@pytest.mark.contract
class TestTeamspaceCrud:
    @pytest.mark.django_db
    def test_admin_enables_a_global_teamspace_and_lead_is_a_member(
        self, session_client, workspace, project, members, backend
    ):
        payload = {"global_team_id": str(backend.id), "name": "Ignored", "lead_id": str(members["carol"].id)}
        response = session_client.post(base_url(workspace, project), payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        # the project teamspace takes the global teamspace's name
        assert response.data["name"] == "Backend"
        assert response.data["global_team_id"] == str(backend.id)
        assert response.data["lead_id"] == str(members["carol"].id)
        # its members are the project's members in Backend: carol only
        assert response.data["member_ids"] == [str(members["carol"].id)]
        team = ProjectTeam.objects.get(pk=response.data["id"])
        assert team.project_id == project.id
        assert ProjectTeamActivity.objects.filter(team=team, verb="created").exists()
        # leading never changes the workspace role
        assert WorkspaceMember.objects.get(workspace=workspace, member=members["carol"]).role == 15

    @pytest.mark.django_db
    def test_teamspaces_say_whether_they_appear_on_the_dashboard(
        self, session_client, workspace, project, members, frontend, team
    ):
        # the project's members page shows a lead picker for each teamspace on the dashboard
        url = base_url(workspace, project)
        assert session_client.get(url).data[0]["appear_on_dashboard"] is False
        GlobalTeam.objects.filter(pk=frontend.pk).update(appear_on_dashboard=True)
        assert session_client.get(url).data[0]["appear_on_dashboard"] is True
        response = session_client.patch(f"{url}{team.id}/", {"lead_id": str(members["bob"].id)}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["appear_on_dashboard"] is True
        assert response.data["lead_id"] == str(members["bob"].id)

    @pytest.mark.django_db
    def test_project_level_teamspaces_cannot_be_made_up(self, session_client, workspace, project, create_user):
        # no global teamspace: refused, whatever the name
        response = session_client.post(base_url(workspace, project), {"name": "Made up"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # another workspace's global teamspace: refused
        other_ws = Workspace.objects.create(name="Other", owner=create_user, slug=f"other-{uuid4().hex[:6]}")
        foreign = GlobalTeam.objects.create(workspace=other_ws, name="DBA")
        response = session_client.post(base_url(workspace, project), {"global_team_id": str(foreign.id)}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_a_global_teamspace_is_enabled_once_per_project(self, session_client, workspace, project, team):
        response = session_client.post(
            base_url(workspace, project), {"global_team_id": str(team.global_team_id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_members_are_the_project_members_in_the_department(
        self, session_client, workspace, project, members, frontend, backend
    ):
        url = base_url(workspace, project)
        # dave is in Backend but not (yet) in the project
        dave = make_user("dave")
        WorkspaceMember.objects.create(workspace=workspace, member=dave, role=15)
        GlobalTeamMember.objects.create(workspace=workspace, team=backend, member=dave)
        response = session_client.post(
            f"{url}enable/", {"global_team_ids": [str(frontend.id), str(backend.id)]}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        by_name = {team["name"]: team for team in response.data}
        assert set(by_name["Frontend"]["member_ids"]) == {str(members["alice"].id), str(members["bob"].id)}
        assert by_name["Backend"]["member_ids"] == [str(members["carol"].id)]
        backend_url = f"{url}{by_name['Backend']['id']}/"
        session_client.patch(backend_url, {"lead_id": str(members["carol"].id)}, format="json")

        # added to the project, dave joins Backend on his own
        members_url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/members/"
        response = session_client.post(
            members_url, {"members": [{"member_id": str(dave.id), "role": 15}]}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert set(session_client.get(backend_url).data["member_ids"]) == {str(members["carol"].id), str(dave.id)}

        # carol leaves the project: she leaves Backend and stops leading it
        membership = ProjectMember.objects.get(project=project, member=members["carol"])
        assert session_client.delete(f"{members_url}{membership.id}/").status_code == status.HTTP_204_NO_CONTENT
        data = session_client.get(backend_url).data
        assert data["member_ids"] == [str(dave.id)] and data["lead_id"] is None

    @pytest.mark.django_db
    def test_lead_must_be_one_of_the_teamspace_members(self, session_client, workspace, project, members, backend):
        url = base_url(workspace, project)
        # alice is in Frontend, not Backend
        response = session_client.post(
            url, {"global_team_id": str(backend.id), "lead_id": str(members["alice"].id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "the project's members in Backend" in str(response.data["lead_ids"])
        # an inactive project member isn't a member of the teamspace either
        ProjectMember.objects.filter(project=project, member=members["carol"]).update(is_active=False)
        response = session_client.post(
            url, {"global_team_id": str(backend.id), "lead_id": str(members["carol"].id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # members can't be picked by hand
        response = session_client.post(
            url, {"global_team_id": str(backend.id), "member_ids": [str(members["alice"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Project settings, Members" in str(response.data["member_ids"])

    @pytest.mark.django_db
    def test_guest_cannot_be_member_or_lead(self, session_client, workspace, project, members, backend):
        # even when placed in the global team, a project guest can't join the project teamspace
        GlobalTeamMember.objects.create(workspace=workspace, team=backend, member=members["guest"])
        url = base_url(workspace, project)
        payload = {"global_team_id": str(backend.id), "member_ids": [str(members["guest"].id)]}
        assert session_client.post(url, payload, format="json").status_code == status.HTTP_400_BAD_REQUEST
        payload = {"global_team_id": str(backend.id), "lead_id": str(members["guest"].id)}
        assert session_client.post(url, payload, format="json").status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_non_project_user_cannot_be_member(self, session_client, workspace, project, backend):
        outsider = make_user("outsider")
        WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15)
        GlobalTeamMember.objects.create(workspace=workspace, team=backend, member=outsider)
        response = session_client.post(
            base_url(workspace, project),
            {"global_team_id": str(backend.id), "member_ids": [str(outsider.id)]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_name_follows_the_global_teamspace(self, session_client, workspace, project, team):
        response = session_client.patch(f"{base_url(workspace, project)}{team.id}/", {"name": "Renamed"}, format="json")
        assert response.status_code == status.HTTP_200_OK and response.data["name"] == "Frontend"

    @pytest.mark.django_db
    def test_members_cannot_create_update_or_delete(self, workspace, project, members, team):
        client = client_for(members["alice"])  # even the team lead is not a project admin
        url = base_url(workspace, project)
        payload = {"global_team_id": str(team.global_team_id)}
        assert client.post(url, payload, format="json").status_code == status.HTTP_403_FORBIDDEN
        assert client.patch(f"{url}{team.id}/", {"name": "Renamed"}, format="json").status_code == 403
        assert client.delete(f"{url}{team.id}/").status_code == status.HTTP_403_FORBIDDEN
        # but they can read
        response = client.get(url)
        assert response.status_code == status.HTTP_200_OK
        assert [item["id"] for item in response.data] == [str(team.id)]

    @pytest.mark.django_db
    def test_guest_cannot_view_teamspaces(self, workspace, project, members, team):
        response = client_for(members["guest"]).get(base_url(workspace, project))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_changing_the_lead_records_activity(self, session_client, workspace, project, members, team):
        url = f"{base_url(workspace, project)}{team.id}/"
        response = session_client.patch(url, {"lead_id": str(members["bob"].id)}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["lead_id"] == str(members["bob"].id)
        assert set(response.data["member_ids"]) == {str(members["alice"].id), str(members["bob"].id)}
        assert ProjectTeamActivity.objects.filter(team=team, field="lead").exists()
        # carol is in Backend: she can't lead Frontend, and members can't be sent
        assert session_client.patch(url, {"lead_id": str(members["carol"].id)}, format="json").status_code == 400
        response = session_client.patch(url, {"member_ids": [str(members["bob"].id)]}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_existing_rows_are_brought_in_line(self, session_client, workspace, project, members, backend, team):
        # from before the rule: Backend led by bob (Frontend) with alice (Frontend) as a member
        other = ProjectTeam.objects.create(project=project, global_team=backend, name="Backend", lead=members["bob"])
        ProjectTeamMember.objects.create(team=other, member=members["alice"], project=project)
        response = session_client.patch(
            f"{base_url(workspace, project)}{other.id}/", {"description": "Services"}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["member_ids"] == [str(members["carol"].id)]
        assert response.data["lead_id"] is None
        assert ProjectTeamActivity.objects.filter(team=other, field="members", verb="removed").exists()

    @pytest.mark.django_db
    def test_members_cannot_be_added_or_removed_one_by_one(self, session_client, workspace, project, members, team):
        url = f"{base_url(workspace, project)}{team.id}/members/"
        assert session_client.delete(f"{url}{members['bob'].id}/").status_code == status.HTTP_400_BAD_REQUEST
        response = session_client.post(url, {"member_ids": [str(members["carol"].id)]}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(ProjectTeamMember.objects.filter(team=team).values_list("member_id", flat=True)) == {
            members["alice"].id,
            members["bob"].id,
        }

    @pytest.mark.django_db
    def test_soft_delete(self, session_client, workspace, project, team):
        response = session_client.delete(f"{base_url(workspace, project)}{team.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not ProjectTeam.objects.filter(pk=team.pk).exists()
        assert ProjectTeam.all_objects.filter(pk=team.pk).exists()

    @pytest.mark.django_db
    def test_teamspace_of_another_project_is_404(self, session_client, workspace, project, create_user, team):
        other = Project.objects.create(
            name="Other", identifier="OTH", workspace=workspace, created_by=create_user, teamspace_view=True
        )
        ProjectMember.objects.create(project=other, member=create_user, role=20, is_active=True)
        response = session_client.get(f"{base_url(workspace, other)}{team.id}/")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert session_client.get(base_url(workspace, other)).data == []


@pytest.mark.contract
class TestTeamspaceWorkItemScoping:
    @pytest.mark.django_db
    def test_cycle_metrics_only_count_team_work_items(self, session_client, workspace, project, members, states, team):
        """34 work items in the cycle, 14 assigned to team members: the teamspace sees 14."""
        cycle = Cycle.objects.create(
            name="Cycle 1",
            project=project,
            owned_by=members["alice"],
            start_date=timezone.now() - timedelta(days=1),
            end_date=timezone.now() + timedelta(days=6),
        )
        team_items = []
        # 14 team items: 6 completed, 2 cancelled, 6 started; one is shared with a non-team assignee
        for index in range(14):
            state = states["completed"] if index < 6 else states["cancelled"] if index < 8 else states["started"]
            assignees = [members["alice"] if index % 2 else members["bob"]]
            if index == 0:
                assignees.append(members["carol"])
            team_items.append(make_issue(project, state, assignees, name=f"Team {index}"))
        # 20 items assigned to non-team members or nobody, mostly completed to prove they are ignored
        other_items = [
            make_issue(project, states["completed"], [members["carol"]] if index % 2 else [], name=f"Other {index}")
            for index in range(20)
        ]
        for issue in team_items + other_items:
            CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)

        url = f"{base_url(workspace, project)}{team.id}/cycles/"
        listing = session_client.get(url)
        assert listing.status_code == status.HTTP_200_OK
        cycle_data = next(item for item in listing.data if str(item["id"]) == str(cycle.id))
        assert cycle_data["total_issues"] == 14
        assert cycle_data["project_total_issues"] == 34
        assert cycle_data["completed_issues"] == 6
        assert cycle_data["cancelled_issues"] == 2
        assert cycle_data["started_issues"] == 6
        assert cycle_data["progress"] == 50  # 6 completed of 12 non-cancelled team items
        assert cycle_data["status"] == "CURRENT"

        detail = session_client.get(f"{url}{cycle.id}/")
        assert detail.status_code == status.HTTP_200_OK
        distribution = detail.data["distribution"]
        assert len(distribution["work_items"]) == 14
        assert distribution["state_groups"]["completed"] == 6
        # carol shares one team item but is not a team member, so she is not reported
        assert {entry["assignee_id"] for entry in distribution["assignees"]} == {
            str(members["alice"].id),
            str(members["bob"].id),
        }

    @pytest.mark.django_db
    def test_work_items_endpoint_returns_only_team_items(
        self, session_client, workspace, project, members, states, team
    ):
        team_issue = make_issue(project, states["started"], [members["bob"]], name="Team item")
        make_issue(project, states["started"], [members["carol"]], name="Not team")
        make_issue(project, states["started"], [], name="Unassigned")

        response = session_client.get(
            f"{base_url(workspace, project)}{team.id}/work-items/?per_page=100&cursor=100:0:0"
        )
        assert response.status_code == status.HTTP_200_OK
        ids = [str(item["id"]) for item in response.data["results"]]
        assert ids == [str(team_issue.id)]
        assert response.data["total_count"] == 1

    @pytest.mark.django_db
    def test_progress_counts_overdue_and_members(self, session_client, workspace, project, members, states, team):
        yesterday = timezone.localdate() - timedelta(days=1)
        make_issue(project, states["started"], [members["alice"]], target_date=yesterday)
        make_issue(project, states["completed"], [members["bob"]], target_date=yesterday)
        make_issue(project, states["started"], [members["carol"]], target_date=yesterday)

        response = session_client.get(f"{base_url(workspace, project)}{team.id}/progress/")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["total_work_items"] == 2
        assert response.data["overdue_work_items"] == 1
        by_member = {entry["member_id"]: entry for entry in response.data["by_member"]}
        assert by_member[str(members["bob"].id)]["completed"] == 1

    @pytest.mark.django_db
    def test_relations_include_team_dependencies(self, session_client, workspace, project, members, states, team):
        blocked = make_issue(project, states["started"], [members["alice"]], name="Blocked")
        blocker = make_issue(project, states["started"], [members["carol"]], name="Blocker")
        IssueRelation.objects.create(issue=blocked, related_issue=blocker, relation_type="blocked_by", project=project)
        unrelated = make_issue(project, states["started"], [members["carol"]])
        IssueRelation.objects.create(
            issue=unrelated, related_issue=blocker, relation_type="blocked_by", project=project
        )

        response = session_client.get(f"{base_url(workspace, project)}{team.id}/relations/")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["edges"] == [
            {"id": response.data["edges"][0]["id"], "blocking_id": str(blocker.id), "blocked_id": str(blocked.id)}
        ]


@pytest.mark.contract
class TestTeamspacePagesSharing:
    def pages_url(self, workspace, project, team):
        return f"{base_url(workspace, project)}{team.id}/pages/"

    @pytest.mark.django_db
    def test_pages_default_to_teamspace_scope(self, workspace, project, members, team):
        response = client_for(members["alice"]).post(
            self.pages_url(workspace, project, team), {"name": "Spec", "access_level": "project"}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["access_level"] == "teamspace"

        page_id = response.data["id"]
        assert (
            client_for(members["bob"]).get(f"{self.pages_url(workspace, project, team)}{page_id}/").status_code == 200
        )
        # carol is a project member but not in the teamspace
        assert (
            client_for(members["carol"]).get(f"{self.pages_url(workspace, project, team)}{page_id}/").status_code == 404
        )
        assert client_for(members["carol"]).get(self.pages_url(workspace, project, team)).data == []

    @pytest.mark.django_db
    def test_non_team_member_cannot_create_page(self, workspace, project, members, team):
        response = client_for(members["carol"]).post(
            self.pages_url(workspace, project, team), {"name": "X"}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_five_access_tiers(self, workspace, project, members, team, api_client):
        alice, bob, carol = members["alice"], members["bob"], members["carol"]
        pages_url = self.pages_url(workspace, project, team)
        page_id = client_for(alice).post(pages_url, {"name": "Notes"}, format="json").data["id"]
        share_url = f"{pages_url}{page_id}/share/"
        detail_url = f"{pages_url}{page_id}/"
        shared_list_url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/team-pages/"

        # private: only the author
        assert client_for(alice).patch(share_url, {"access_level": "private"}, format="json").status_code == 200
        assert client_for(bob).get(detail_url).status_code == 404

        # project: every project member, and listed in the project's pages
        assert client_for(alice).patch(share_url, {"access_level": "project"}, format="json").status_code == 200
        assert client_for(carol).get(detail_url).status_code == 200
        assert [page["id"] for page in client_for(carol).get(shared_list_url).data] == [page_id]

        # specific users: author + invitees only
        response = client_for(alice).patch(
            share_url, {"access_level": "specific_users", "shared_user_ids": [str(carol.id)]}, format="json"
        )
        assert response.status_code == 200
        assert client_for(carol).get(detail_url).status_code == 200
        assert client_for(bob).get(detail_url).status_code == 404
        assert client_for(carol).get(shared_list_url).data == []

        # guests can never be invited
        response = client_for(alice).patch(
            share_url, {"access_level": "specific_users", "shared_user_ids": [str(members["guest"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        # public link: only for logged-in members and guests of the project
        response = client_for(alice).patch(share_url, {"access_level": "public"}, format="json")
        token = response.data["secret_token"]
        assert token
        public_url = f"/api/public/team-pages/{token}/"
        assert api_client.get(public_url).status_code == 401
        api_client = client_for(members["guest"])
        assert api_client.get(public_url).status_code == 200
        assert api_client.get(public_url).data["name"] == "Notes"

        # its images too, and only its own
        from plane.db.models import FileAsset, ProjectTeamPage

        shown = FileAsset.objects.create(
            attributes={"name": "a.png", "type": "image/png"},
            asset="x/a.png",
            workspace=workspace,
            project=project,
            is_uploaded=True,
            entity_type=FileAsset.EntityTypeContext.PAGE_DESCRIPTION,
        )
        ProjectTeamPage.objects.filter(pk=page_id).update(
            description_html=f'<image-component src="{shown.id}"></image-component>'
        )
        with mock.patch(
            "plane.utils.public_page_assets.S3Storage.generate_presigned_url", return_value="https://files.test/a"
        ):
            assert api_client.get(f"{public_url}assets/{shown.id}/")["Location"] == "https://files.test/a"
            assert api_client.get(f"{public_url}assets/{uuid.uuid4()}/").status_code == 404

        # moving off the public tier revokes the link
        client_for(alice).patch(share_url, {"access_level": "teamspace"}, format="json")
        assert api_client.get(public_url).status_code == 404

    @pytest.mark.django_db
    def test_non_team_member_cannot_change_sharing(self, workspace, project, members, team):
        pages_url = self.pages_url(workspace, project, team)
        page_id = client_for(members["alice"]).post(pages_url, {"name": "Notes"}, format="json").data["id"]
        client_for(members["alice"]).patch(f"{pages_url}{page_id}/share/", {"access_level": "project"}, format="json")
        response = client_for(members["carol"]).patch(
            f"{pages_url}{page_id}/share/", {"access_level": "public"}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_page_html_is_sanitized(self, workspace, project, members, team):
        response = client_for(members["alice"]).post(
            self.pages_url(workspace, project, team),
            {"name": "XSS", "description_html": "<p>ok</p><script>alert(1)</script>"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert "<script" not in response.data["description_html"]


@pytest.mark.contract
class TestTeamspaceComments:
    @pytest.mark.django_db
    def test_any_project_member_can_comment_but_only_author_edits(self, workspace, project, members, team):
        url = f"{base_url(workspace, project)}{team.id}/comments/"
        response = client_for(members["carol"]).post(url, {"comment_html": "<p>Hello team</p>"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        comment_id = response.data["id"]

        response = client_for(members["alice"]).patch(
            f"{url}{comment_id}/", {"comment_html": "<p>x</p>"}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert client_for(members["guest"]).get(url).status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_empty_comment_rejected(self, workspace, project, members, team):
        url = f"{base_url(workspace, project)}{team.id}/comments/"
        response = client_for(members["alice"]).post(url, {"comment_html": "<p></p>"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestTeamspaceOverviewDetails:
    @pytest.mark.django_db
    def test_progress_chart_and_linked_counts(self, session_client, workspace, project, members, states, team):
        today = timezone.localdate()
        make_issue(project, states["completed"], [members["alice"]], target_date=today)
        make_issue(project, states["started"], [members["bob"]], target_date=today)
        make_issue(project, states["backlog"], [members["bob"]], target_date=today)  # not on the chart
        make_issue(project, states["started"], [members["bob"]])  # no due date
        make_issue(project, states["started"], [members["carol"]], target_date=today)  # not a team item

        response = session_client.get(f"{base_url(workspace, project)}{team.id}/progress/")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["chart"]["due_date"] == [{"key": today.isoformat(), "pending": 1, "completed": 1}]
        assert response.data["no_due_date_work_items"] == 1
        assert response.data["linked"] == {"cycles": 0, "views": 0, "pages": 0}

    @pytest.mark.django_db
    def test_relation_nodes_carry_assignees_and_priority(
        self, session_client, workspace, project, members, states, team
    ):
        blocked = make_issue(project, states["started"], [members["alice"]], priority="high")
        blocker = make_issue(project, states["started"], [members["carol"]], priority="urgent")
        IssueRelation.objects.create(issue=blocked, related_issue=blocker, relation_type="blocked_by", project=project)

        response = session_client.get(f"{base_url(workspace, project)}{team.id}/relations/")
        nodes = {node["id"]: node for node in response.data["nodes"]}
        assert nodes[str(blocker.id)]["assignee_ids"] == [str(members["carol"].id)]
        assert nodes[str(blocker.id)]["priority"] == "urgent"
        assert nodes[str(blocker.id)]["is_team_work_item"] is False
        assert nodes[str(blocked.id)]["is_team_work_item"] is True

    @pytest.mark.django_db
    def test_cycle_burndown_uses_team_scope(self, session_client, workspace, project, members, states, team):
        cycle = Cycle.objects.create(
            name="Sprint",
            project=project,
            owned_by=members["alice"],
            start_date=timezone.now() - timedelta(days=2),
            end_date=timezone.now() + timedelta(days=2),
        )
        items = [make_issue(project, states["completed"], [members["alice"]])] + [
            make_issue(project, states["started"], [members["bob"]]) for _ in range(3)
        ]
        items.append(make_issue(project, states["started"], [members["carol"]]))  # outside the team
        for issue in items:
            CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)

        response = session_client.get(f"{base_url(workspace, project)}{team.id}/cycles/")
        data = next(item for item in response.data if str(item["id"]) == str(cycle.id))
        burndown = data["burndown"]
        assert len(burndown) == 5
        assert burndown[0]["ideal"] == 4  # team scope, not the 5 project items
        assert burndown[-1]["ideal"] == 0
        assert burndown[-1]["pending"] is None  # future day
        assert burndown[2]["pending"] == 3  # one team item completed today
        assert data["trailing_by"] == 1  # 3 pending against an ideal of 2


@pytest.mark.contract
class TestGlobalTeamspaces:
    def url(self, workspace, team=None):
        return f"/api/workspaces/{workspace.slug}/global-teams/" + (f"{team.id}/" if team else "")

    @pytest.mark.django_db
    def test_admin_creates_global_teamspaces_and_everyone_reads_them(self, session_client, workspace, members):
        response = session_client.post(
            self.url(workspace),
            {"name": "DBA", "member_ids": [str(members["alice"].id)], "is_default": True},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        dba = next(item for item in response.data["teams"] if item["name"] == "DBA")
        assert dba["is_default"] is True and dba["member_ids"] == [str(members["alice"].id)]
        # people in no global teamspace are listed so admins can place them (guests can't be placed)
        assert str(members["bob"].id) in response.data["unassigned_member_ids"]
        assert str(members["guest"].id) not in response.data["unassigned_member_ids"]

        client = client_for(members["bob"])
        assert client.get(self.url(workspace)).status_code == status.HTTP_200_OK
        assert client.post(self.url(workspace), {"name": "Nope"}, format="json").status_code == 403

        duplicate = session_client.post(self.url(workspace), {"name": "dba"}, format="json")
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        guest = session_client.post(
            self.url(workspace), {"name": "Guests", "member_ids": [str(members["guest"].id)]}, format="json"
        )
        assert guest.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_appear_on_dashboard_is_off_until_switched_on(self, session_client, workspace, frontend):
        assert frontend.appear_on_dashboard is False
        created = session_client.post(self.url(workspace), {"name": "Data"}, format="json")
        assert next(item for item in created.data["teams"] if item["name"] == "Data")["appear_on_dashboard"] is False

        response = session_client.patch(self.url(workspace, frontend), {"appear_on_dashboard": True}, format="json")
        assert response.status_code == status.HTTP_200_OK
        frontend.refresh_from_db()
        assert frontend.appear_on_dashboard is True

        invalid = session_client.patch(self.url(workspace, frontend), {"appear_on_dashboard": "yes"}, format="json")
        assert invalid.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_only_one_default_and_renames_reach_projects(self, session_client, workspace, members, frontend, team):
        backend = GlobalTeam.objects.create(workspace=workspace, name="Backend", is_default=True)
        response = session_client.patch(
            self.url(workspace, frontend), {"name": "Web", "is_default": True}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        backend.refresh_from_db()
        assert backend.is_default is False
        team.refresh_from_db()
        assert team.name == "Web"

    @pytest.mark.django_db
    def test_changing_department_moves_people_between_teamspaces(
        self, session_client, workspace, project, members, frontend, backend, team
    ):
        alice, bob, carol = (str(members[key].id) for key in ("alice", "bob", "carol"))
        backend_team = ProjectTeam.objects.create(project=project, global_team=backend, name="Backend")
        # alice, Frontend's lead, moves to Backend: she leaves Frontend (and its lead) and joins Backend
        response = session_client.patch(self.url(workspace, frontend), {"member_ids": [bob]}, format="json")
        assert response.status_code == status.HTTP_200_OK
        response = session_client.patch(self.url(workspace, backend), {"member_ids": [carol, alice]}, format="json")
        assert response.status_code == status.HTTP_200_OK
        team.refresh_from_db()
        assert team.lead_id is None
        frontend_ids = {str(member_id) for member_id in team.team_members.values_list("member_id", flat=True)}
        backend_ids = {str(member_id) for member_id in backend_team.team_members.values_list("member_id", flat=True)}
        assert frontend_ids == {bob} and backend_ids == {alice, carol}

    @pytest.mark.django_db
    def test_a_person_is_in_one_global_team_only(self, session_client, workspace, members, frontend, create_user):
        dba = GlobalTeam.objects.create(workspace=workspace, name="DBA")
        # alice is in Frontend, so she isn't offered to DBA again
        response = session_client.patch(
            self.url(workspace, dba), {"member_ids": [str(members["alice"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Frontend" in response.data["error"]
        # unassigned people can join
        dave = make_user("dave")
        WorkspaceMember.objects.create(workspace=workspace, member=dave, role=15)
        response = session_client.patch(self.url(workspace, dba), {"member_ids": [str(dave.id)]}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert str(dave.id) not in response.data["unassigned_member_ids"]

    @pytest.mark.django_db
    @pytest.mark.parametrize("change", ["suspended", "made_guest"])
    def test_a_member_who_left_or_became_a_guest_does_not_block_adding_others(
        self, session_client, workspace, members, frontend, change
    ):
        # bob, in Frontend, is suspended or made a guest; the app still sends him back with the team's list
        row = WorkspaceMember.objects.get(workspace=workspace, member=members["bob"])
        if change == "suspended":
            row.is_active = False
        else:
            row.role = 5
        row.save()
        dave = make_user("dave")
        WorkspaceMember.objects.create(workspace=workspace, member=dave, role=15)
        member_ids = [str(members["alice"].id), str(members["bob"].id), str(dave.id)]
        response = session_client.patch(self.url(workspace, frontend), {"member_ids": member_ids}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        team = next(item for item in response.data["teams"] if item["id"] == str(frontend.id))
        # dave joins, and bob keeps his place (to have it back if reactivated)
        assert set(team["member_ids"]) == set(member_ids)
        # but such a person still can't be newly added anywhere
        dba = GlobalTeam.objects.create(workspace=workspace, name="DBA")
        GlobalTeamMember.objects.filter(member=members["bob"]).delete(soft=False)
        refused = session_client.patch(
            self.url(workspace, dba), {"member_ids": [str(members["bob"].id)]}, format="json"
        )
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert members["bob"].display_name in refused.data["error"]

    @pytest.mark.django_db
    def test_the_kpi_template_is_set_on_the_global_team(self, session_client, workspace, project, frontend, team):
        response = session_client.patch(self.url(workspace, frontend), {"kpi_template_key": "nope"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        ProjectTeam.objects.filter(pk=team.pk).update(kpi_template_key="other")
        response = session_client.patch(
            self.url(workspace, frontend), {"kpi_template_key": "development"}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert next(item for item in response.data["teams"] if item["id"] == str(frontend.id))["kpi_template_key"] == (
            "development"
        )
        team.refresh_from_db()
        assert team.kpi_template_key == "development"
        # a project teamspace follows its global team and can't pick its own
        ProjectTeam.objects.filter(pk=team.pk).update(kpi_template_key="other")
        team_url = f"{base_url(workspace, project)}{team.id}/"
        session_client.patch(team_url, {"kpi_template_key": "development"}, format="json")
        team.refresh_from_db()
        assert team.kpi_template_key == "other"

    @pytest.mark.django_db
    def test_a_global_team_in_use_cannot_be_deleted(self, session_client, workspace, frontend, backend, team):
        assert session_client.delete(self.url(workspace, frontend)).status_code == status.HTTP_400_BAD_REQUEST
        assert session_client.delete(self.url(workspace, backend)).status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_enable_several_when_creating_a_project(self, session_client, workspace, create_user, frontend, backend):
        project = Project.objects.create(name="New", identifier="NEW", workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/teams/enable/"
        response = session_client.post(url, {"global_team_ids": [str(frontend.id), str(backend.id)]}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert sorted(item["name"] for item in response.data) == ["Backend", "Frontend"]
        project.refresh_from_db()
        assert project.teamspace_view is True
        # enabling again changes nothing
        response = session_client.post(url, {"global_team_ids": [str(frontend.id)]}, format="json")
        assert response.status_code == status.HTTP_200_OK and len(response.data) == 2


@pytest.mark.contract
class TestEveryoneHasAGlobalTeamspace:
    @pytest.mark.django_db
    def test_new_people_go_to_the_chosen_team_or_the_default(self, workspace, members, backend):
        from plane.utils.global_teams import place_in_global_team

        newcomer = make_user("new")
        WorkspaceMember.objects.create(workspace=workspace, member=newcomer, role=15)
        assert place_in_global_team(workspace.id, [newcomer.id]) == 1
        # the workspace has teams but no default: its first team becomes the default and the newcomer is in it;
        # the standard teamspaces are only created for a workspace that never had any
        backend.refresh_from_db()
        assert backend.is_default
        assert GlobalTeamMember.objects.filter(team=backend, member=newcomer).exists()
        assert not GlobalTeam.objects.filter(workspace=workspace, name="Scrum").exists()

        chosen = make_user("chosen")
        WorkspaceMember.objects.create(workspace=workspace, member=chosen, role=15)
        assert place_in_global_team(workspace.id, [chosen.id], backend.id) == 1
        assert list(GlobalTeamMember.objects.filter(member=chosen).values_list("team_id", flat=True)) == [backend.id]

        # people already in a team stay put, and guests aren't placed
        assert place_in_global_team(workspace.id, [members["carol"].id, members["guest"].id]) == 0

    @pytest.mark.django_db
    def test_an_invite_carries_the_teamspace(self, session_client, workspace, backend, create_user):
        url = f"/api/workspaces/{workspace.slug}/invitations/"
        email = f"invitee-{uuid4().hex[:6]}@eaglelionsystems.com"
        with (
            mock.patch("plane.app.views.workspace.invite.workspace_invitation.delay"),
        ):
            other_ws = Workspace.objects.create(name="Other", owner=create_user, slug=f"other-{uuid4().hex[:6]}")
            foreign = GlobalTeam.objects.create(workspace=other_ws, name="Elsewhere")
            payload = {"emails": [{"email": email, "role": 15, "global_team_id": str(foreign.id)}]}
            assert session_client.post(url, payload, format="json").status_code == status.HTTP_400_BAD_REQUEST

            payload = {"emails": [{"email": email, "role": 15, "global_team_id": str(backend.id)}]}
            assert session_client.post(url, payload, format="json").status_code == status.HTTP_200_OK

            invitee = User.objects.create(email=email, username=f"invitee_{uuid4().hex[:6]}")
            invite = workspace.workspace_member_invite.get(email=email)
            assert invite.global_team_id == backend.id
            response = client_for(invitee).post(
                "/api/users/me/workspaces/invitations/", {"invitations": [str(invite.id)]}, format="json"
            )
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert list(GlobalTeamMember.objects.filter(member=invitee).values_list("team_id", flat=True)) == [backend.id]


@pytest.mark.contract
class TestTeamspaceDiscussionAndViews:
    @pytest.fixture(autouse=True)
    def no_mention_jobs(self):
        with mock.patch("plane.app.views.project_team.comments.teamspace_comment_mention_notifications.delay"):
            yield

    @pytest.mark.django_db
    def test_comment_life_cycle(self, session_client, workspace, project, members, team):
        url = f"{base_url(workspace, project)}{team.id}/comments/"
        alice, bob = client_for(members["alice"]), client_for(members["bob"])
        created = alice.post(url, {"comment_html": "<p>Plan</p><script>x()</script>"}, format="json")
        assert created.status_code == 201 and "<script" not in created.data["comment_html"]
        comment_id = created.data["id"]
        edited = alice.patch(f"{url}{comment_id}/", {"comment_html": "<p>Plan v2</p>"}, format="json")
        assert edited.status_code == 200 and edited.data["edited_at"]
        assert "Plan v2" in str(bob.get(url).data)
        assert bob.delete(f"{url}{comment_id}/").status_code == 403
        second = bob.post(url, {"comment_html": "<p>Mine</p>"}, format="json").data["id"]
        assert bob.delete(f"{url}{second}/").status_code == 204
        assert session_client.delete(f"{url}{comment_id}/").status_code == 204  # admins tidy up
        assert client_for(members["alice"]).get(url).data == []

    @pytest.mark.django_db
    def test_teamspace_views(self, session_client, workspace, project, members, team):
        url = f"{base_url(workspace, project)}{team.id}/views/"
        alice, bob, carol = (client_for(members[k]) for k in ("alice", "bob", "carol"))
        assert carol.post(url, {"name": "Mine"}, format="json").status_code == 403  # not in the teamspace
        created = alice.post(url, {"name": "Urgent", "rich_filters": {"priority": "urgent"}}, format="json")
        assert created.status_code == 201, created.data
        view_id = created.data["id"]
        assert carol.get(url).status_code == 200 and carol.get(f"{url}{view_id}/").data["name"] == "Urgent"
        assert bob.patch(f"{url}{view_id}/", {"name": "x"}, format="json").status_code == 403
        assert alice.post(url, {"name": "  "}, format="json").status_code == 400
        assert alice.patch(f"{url}{view_id}/", {"rich_filters": "x"}, format="json").status_code == 400
        assert session_client.patch(f"{url}{view_id}/", {"name": "Urgent now"}, format="json").status_code == 200
        assert bob.delete(f"{url}{view_id}/").status_code == 403
        assert alice.delete(f"{url}{view_id}/").status_code == 204


@pytest.mark.contract
class TestTeamspacePageEditing:
    def pages_url(self, workspace, project, team):
        return f"{base_url(workspace, project)}{team.id}/pages/"

    @pytest.mark.django_db
    def test_who_edits_and_deletes(self, session_client, workspace, project, members, team):
        url = self.pages_url(workspace, project, team)
        alice, bob, carol = (client_for(members[k]) for k in ("alice", "bob", "carol"))
        page_id = alice.post(url, {"name": "Notes"}, format="json").data["id"]
        detail, share = f"{url}{page_id}/", f"{url}{page_id}/share/"
        assert bob.patch(detail, {"name": "Team notes"}, format="json").status_code == 200  # teamspace member
        assert carol.patch(detail, {"name": "x"}, format="json").status_code == 404  # can't even see it
        alice.patch(share, {"access_level": "project"}, format="json")
        assert carol.patch(detail, {"name": "Project notes"}, format="json").status_code == 200
        assert carol.get(share).status_code == 403  # sharing is for the team and admins
        assert alice.get(share).status_code == 200
        # view-only sharing: readers read, the author and admins still edit
        alice.patch(share, {"access_level": "project", "can_edit": False}, format="json")
        assert carol.get(detail).data["can_edit"] is False
        assert carol.patch(detail, {"name": "x"}, format="json").status_code == 403
        assert session_client.patch(detail, {"name": "Admin edit"}, format="json").status_code == 200
        assert carol.delete(detail).status_code == 403
        alice.patch(share, {"access_level": "public"}, format="json")
        assert session_client.delete(detail).status_code == 204
        from plane.db.models import ProjectTeamPage

        assert ProjectTeamPage.all_objects.get(pk=page_id).secret_token is None

    @pytest.mark.django_db
    def test_private_pages_stay_private_even_from_admins(self, session_client, workspace, project, members, team):
        url = self.pages_url(workspace, project, team)
        alice = client_for(members["alice"])
        page_id = alice.post(url, {"name": "Diary"}, format="json").data["id"]
        alice.patch(f"{url}{page_id}/share/", {"access_level": "private"}, format="json")
        assert session_client.get(f"{url}{page_id}/").status_code == 404
        assert alice.patch(f"{url}{page_id}/", {"name": "Diary 2"}, format="json").status_code == 200


@pytest.mark.contract
class TestTeamspaceSettings:
    @pytest.mark.django_db
    def test_members_activity_and_layout(self, session_client, workspace, project, members, team):
        detail = f"{base_url(workspace, project)}{team.id}/"
        assert session_client.get(detail).data["name"] == "Frontend"
        assert session_client.patch(detail, {"logo_props": {"emoji": "🚀"}}, format="json").status_code == 200
        assert session_client.get(f"{detail}activities/").status_code == 200
        bob = client_for(members["bob"])
        assert bob.get(f"{detail}user-properties/").status_code == 200
        layout = bob.patch(f"{detail}user-properties/", {"display_filters": {"layout": "kanban"}}, format="json")
        assert layout.status_code == 200 and layout.data["display_filters"]["layout"] == "kanban"
        assert bob.patch(f"{detail}user-properties/", {"filters": "x"}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_enabling_unknown_global_teamspaces(self, session_client, workspace, project):
        url = f"{base_url(workspace, project)}enable/"
        assert session_client.post(url, {"global_team_ids": [str(uuid4())]}, format="json").status_code == 400


@pytest.mark.contract
class TestTeamspaceCycleEdges:
    def url(self, workspace, project, team):
        return f"{base_url(workspace, project)}{team.id}/cycles/"

    @pytest.mark.django_db
    def test_a_project_without_sprints_shows_an_empty_list(self, session_client, workspace, project, team):
        response = session_client.get(self.url(workspace, project, team))
        assert response.status_code == status.HTTP_200_OK
        assert response.data == []

    @pytest.mark.django_db
    def test_status_of_draft_upcoming_finished_and_open_ended_sprints(
        self, session_client, workspace, project, members, team
    ):
        now = timezone.now()
        dates = {
            "draft": (None, None),
            "upcoming": (now + timedelta(days=3), now + timedelta(days=9)),
            "finished": (now - timedelta(days=9), now - timedelta(days=3)),
            "no end": (now - timedelta(days=1), None),
            "backwards": (now + timedelta(days=5), now + timedelta(days=1)),
        }
        for name, (start, end) in dates.items():
            Cycle.objects.create(name=name, project=project, owned_by=members["alice"], start_date=start, end_date=end)
        response = session_client.get(self.url(workspace, project, team))
        assert response.status_code == status.HTTP_200_OK
        by_name = {item["name"]: item for item in response.data}
        assert by_name["draft"]["status"] == "DRAFT"
        assert by_name["upcoming"]["status"] == "UPCOMING"
        assert by_name["finished"]["status"] == "COMPLETED"
        assert by_name["no end"]["status"] == "DRAFT"
        # no burn-down without both dates, or when the end is before the start
        for name in ("draft", "no end", "backwards"):
            assert by_name[name]["burndown"] == [] and by_name[name]["trailing_by"] is None

    @pytest.mark.django_db
    def test_estimates_and_labels_count_team_work_items(
        self, session_client, workspace, project, members, states, team
    ):
        from plane.db.models import Estimate, EstimatePoint, IssueLabel, Label
        from plane.utils.estimate_scale import current_points, level_points

        cycle = Cycle.objects.create(
            name="Sprint",
            project=project,
            owned_by=members["alice"],
            start_date=timezone.now() - timedelta(days=1),
            end_date=timezone.now() + timedelta(days=1),
        )
        estimate = Estimate.objects.create(name="Points", project=project, workspace=workspace)
        small = EstimatePoint.objects.create(estimate=estimate, key=1, value="1", project=project, workspace=workspace)
        large = EstimatePoint.objects.create(estimate=estimate, key=3, value="3", project=project, workspace=workspace)
        done = make_issue(project, states["completed"], [members["alice"]], estimate_point=small)
        open_item = make_issue(project, states["started"], [members["bob"]], estimate_point=large)
        bug = Label.objects.create(name="bug", color="#f00", project=project, workspace=workspace)
        for issue in (done, open_item):
            CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)
            IssueLabel.objects.create(issue=issue, label=bug, project=project)

        url = self.url(workspace, project, team)
        data = next(item for item in session_client.get(url).data if str(item["id"]) == str(cycle.id))
        points = current_points(workspace.id)
        assert data["total_estimate_points"] == level_points(points, 1) + level_points(points, 3)
        assert data["completed_estimate_points"] == level_points(points, 1)

        detail = session_client.get(f"{url}{cycle.id}/")
        assert detail.status_code == status.HTTP_200_OK
        assert detail.data["distribution"]["labels"] == [
            {"label_id": str(bug.id), "name": "bug", "color": "#f00", "total": 2, "completed": 1}
        ]
