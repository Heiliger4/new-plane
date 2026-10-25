"""
The staffing flow: people join the workspace as Members and get a department (global teamspace), projects pick
from the workspace's members, each project teamspace holds the project's members of its department, and
directors (Admins holding the Director role) see every project without being anyone's teammate.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    User,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from plane.utils.permissions.access import ensure_roles


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def role_id(workspace, key):
    return str(next(role.id for role in ensure_roles(workspace.id) if role.key == key))


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.project.member.project_add_user_email.delay"),
        mock.patch("plane.app.views.project.base.model_activity.delay"),
        mock.patch("plane.app.views.workspace.invite.workspace_invitation.delay"),
    ):
        yield


@pytest.fixture
def staff(db, workspace, create_user):
    """Two projects, a Frontend department with eve and finn, and eve leading Alpha's Frontend teamspace."""
    frontend = GlobalTeam.objects.create(workspace=workspace, name="Frontend")
    people = {}
    for key in ("eve", "finn"):
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        GlobalTeamMember.objects.create(workspace=workspace, team=frontend, member=user)
        people[key] = user
    alpha = Project.objects.create(
        name="Alpha", identifier="ALP", workspace=workspace, created_by=create_user, teamspace_view=True
    )
    beta = Project.objects.create(name="Beta", identifier="BET", workspace=workspace, created_by=create_user)
    for project in (alpha, beta):
        ProjectMember.objects.create(project=project, member=create_user, role=20)
    for user in people.values():
        ProjectMember.objects.create(project=alpha, member=user, role=15)
    team = ProjectTeam.objects.create(project=alpha, global_team=frontend, name="Frontend", lead=people["eve"])
    for user in people.values():
        ProjectTeamMember.objects.create(team=team, member=user, project=alpha)
    return {"frontend": frontend, "alpha": alpha, "beta": beta, "team": team, **people}


def members_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/members/"


def make_director(session_client, workspace, user):
    url = f"/api/workspaces/{workspace.slug}/roles/members/{user.id}/"
    return session_client.put(url, {"role_id": role_id(workspace, "director")}, format="json")


@pytest.mark.contract
class TestJoiningTheWorkspace:
    @pytest.mark.django_db
    def test_invited_people_join_as_members_by_default(self, session_client, workspace):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/invitations/", {"emails": [{"email": "new@example.com"}]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert WorkspaceMemberInvite.objects.get(workspace=workspace, email="new@example.com").role == 15

    @pytest.mark.django_db
    def test_projects_pick_from_existing_workspace_members_only(self, session_client, workspace, staff):
        outsider = make_user("outsider")
        response = session_client.post(
            members_url(workspace, staff["beta"]),
            {"members": [{"member_id": str(outsider.id), "role": 15}]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Settings, Members" in response.data["error"]
        assert not WorkspaceMember.objects.filter(workspace=workspace, member=outsider).exists()
        # an existing member is added as they are: no new account
        users_before = User.objects.count()
        response = session_client.post(
            members_url(workspace, staff["beta"]),
            {"members": [{"member_id": str(staff["finn"].id), "role": 15}]},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.count() == users_before


@pytest.mark.contract
class TestDirectors:
    @pytest.mark.django_db
    def test_the_director_role_is_admin_based(self, workspace):
        director = next(role for role in ensure_roles(workspace.id) if role.key == "director")
        assert director.base_role == 20

    @pytest.mark.django_db
    def test_a_new_director_sees_every_project_and_leaves_the_teamspaces(self, session_client, workspace, staff):
        eve = staff["eve"]
        response = make_director(session_client, workspace, eve)
        assert response.status_code == status.HTTP_200_OK, response.data
        assert WorkspaceMember.objects.get(workspace=workspace, member=eve).role == 20

        # access to every project, through memberships marked as director access
        for project in (staff["alpha"], staff["beta"]):
            membership = ProjectMember.objects.get(project=project, member=eve)
            assert membership.is_active and membership.role == 20 and membership.director_access
        listed = client_for(eve).get(f"/api/workspaces/{workspace.slug}/projects/")
        assert {str(staff["alpha"].id), str(staff["beta"].id)} <= {str(project["id"]) for project in listed.data}
        assert client_for(eve).get(f"/api/workspaces/{workspace.slug}/projects/{staff['beta'].id}/").status_code == 200

        # no longer a participant: out of the teamspace (and its lead), out of the member lists
        team = staff["team"]
        team.refresh_from_db()
        assert team.lead_id is None
        assert not ProjectTeamMember.objects.filter(team=team, member=eve).exists()
        listed_ids = {str(row["member"]) for row in session_client.get(members_url(workspace, staff["alpha"])).data}
        assert str(eve.id) not in listed_ids
        assert str(staff["finn"].id) in listed_ids

        # still visible, as a director, in workspace member management
        rows = session_client.get(f"/api/workspaces/{workspace.slug}/members/").data
        assert next(row for row in rows if str(row["member"]["id"]) == str(eve.id))["is_director"] is True

    @pytest.mark.django_db
    def test_directors_are_never_assigned_as_participants(self, session_client, workspace, staff):
        eve = staff["eve"]
        make_director(session_client, workspace, eve)
        response = session_client.post(
            members_url(workspace, staff["beta"]), {"members": [{"member_id": str(eve.id), "role": 20}]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # nor made a teamspace lead, even though she is still in Frontend
        url = f"/api/workspaces/{workspace.slug}/projects/{staff['alpha'].id}/teams/{staff['team'].id}/"
        assert session_client.patch(url, {"lead_id": str(eve.id)}, format="json").status_code == 400
        # and her access can't be edited or removed from a project's members
        membership = ProjectMember.objects.get(project=staff["alpha"], member=eve)
        assert session_client.delete(f"{members_url(workspace, staff['alpha'])}{membership.id}/").status_code == 400
        assert client_for(eve).post(f"{members_url(workspace, staff['alpha'])}leave/").status_code == 400

    @pytest.mark.django_db
    def test_new_projects_include_directors(self, session_client, workspace, staff):
        make_director(session_client, workspace, staff["eve"])
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/", {"name": "Gamma", "identifier": "GAM"}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        membership = ProjectMember.objects.get(project_id=response.data["id"], member=staff["eve"])
        assert membership.is_active and membership.director_access

    @pytest.mark.django_db
    def test_taking_the_role_away_removes_the_access(self, session_client, workspace, staff):
        eve = staff["eve"]
        make_director(session_client, workspace, eve)
        url = f"/api/workspaces/{workspace.slug}/roles/members/{eve.id}/"
        response = session_client.put(url, {"role_id": role_id(workspace, "member")}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert WorkspaceMember.objects.get(workspace=workspace, member=eve).role == 15
        assert not ProjectMember.objects.filter(member=eve, is_active=True).exists()

    @pytest.mark.django_db
    def test_a_lead_stays_a_workspace_member(self, session_client, workspace, staff):
        url = f"/api/workspaces/{workspace.slug}/projects/{staff['alpha'].id}/teams/{staff['team'].id}/"
        assert session_client.patch(url, {"lead_id": str(staff["finn"].id)}, format="json").status_code == 200
        member = WorkspaceMember.objects.get(workspace=workspace, member=staff["finn"])
        assert member.role == 15 and member.custom_role_id is None
