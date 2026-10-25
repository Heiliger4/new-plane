"""
Who sees and joins projects (members: only their own projects, joined by invitation), who changes notification
settings (admins their own; members' are managed for them), and that stickies are private and deletable.
"""

# Python imports
import uuid
from unittest import mock

# Third party imports
import pytest
from rest_framework.test import APIClient

# Module imports
from plane.db.models import (
    Project,
    ProjectMember,
    ProjectMemberInvite,
    Sticky,
    User,
    UserNotificationPreference,
    WorkspaceMember,
)


def make_user(prefix):
    uid = uuid.uuid4().hex[:8]
    return User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture(autouse=True)
def quiet_background_tasks():
    with mock.patch("plane.app.views.project.base.recent_visited_task.delay"):
        yield


@pytest.fixture
def setup(db, workspace, create_user):
    member = make_user("member")
    WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
    mine = Project.objects.create(name="Mine", identifier="MIN", workspace=workspace, network=2)
    other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace, network=2)
    for project in (mine, other):
        ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    ProjectMember.objects.create(project=mine, member=member, role=15, is_active=True)
    return {"admin": create_user, "member": member, "mine": mine, "other": other}


@pytest.mark.contract
class TestProjectAccess:
    @pytest.mark.django_db
    def test_members_see_only_the_projects_they_belong_to(self, workspace, setup):
        url = f"/api/workspaces/{workspace.slug}/projects/"
        member_ids = {row["id"] for row in client_for(setup["member"]).get(url).json()}
        assert member_ids == {str(setup["mine"].id)}
        details = client_for(setup["member"]).get(f"{url}details/").json()
        assert {row["id"] for row in details} == {str(setup["mine"].id)}
        admin_ids = {row["id"] for row in client_for(setup["admin"]).get(url).json()}
        assert admin_ids >= {str(setup["mine"].id), str(setup["other"].id)}

    @pytest.mark.django_db
    def test_a_member_cannot_open_a_public_project_they_are_not_in(self, workspace, setup):
        response = client_for(setup["member"]).get(f"/api/workspaces/{workspace.slug}/projects/{setup['other'].id}/")
        assert response.status_code == 403

    @pytest.mark.django_db
    def test_members_join_only_projects_they_were_invited_to(self, workspace, setup):
        url = f"/api/users/me/workspaces/{workspace.slug}/projects/invitations/"
        member, other = setup["member"], setup["other"]
        refused = client_for(member).post(url, {"project_ids": [str(other.id)]}, format="json")
        assert refused.status_code == 403
        assert not ProjectMember.objects.filter(project=other, member=member).exists()

        ProjectMemberInvite.objects.create(
            project=other, workspace=workspace, email=member.email, token=uuid.uuid4().hex, role=15
        )
        joined = client_for(member).post(url, {"project_ids": [str(other.id)]}, format="json")
        assert joined.status_code == 201
        assert ProjectMember.objects.filter(project=other, member=member, is_active=True).exists()

    @pytest.mark.django_db
    def test_the_project_picker_lists_only_the_members_own_projects(self, workspace, setup):
        response = client_for(setup["member"]).get(
            f"/api/workspaces/{workspace.slug}/entity-search/", {"query_type": "project", "query": ""}
        )
        assert response.status_code == 200
        assert {row["name"] for row in response.json()["project"]} == {"Mine"}


@pytest.mark.contract
class TestOwnNotificationSettings:
    url = "/api/users/me/notification-preferences/"

    @pytest.mark.django_db
    def test_admins_change_their_own_settings(self, workspace, setup):
        client = client_for(setup["admin"])
        assert client.get(self.url).json()["managed_by_admin"] is False
        response = client.patch(self.url, {"state_change": False}, format="json")
        assert response.status_code == 200
        assert UserNotificationPreference.objects.get(user=setup["admin"]).state_change is False
        assert client.patch(self.url, {"state_change": "no"}, format="json").status_code == 400
        assert client.patch(self.url, {"user": str(setup["member"].id)}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_members_settings_stay_managed_by_admins(self, workspace, setup):
        client = client_for(setup["member"])
        assert client.get(self.url).json()["managed_by_admin"] is True
        assert client.patch(self.url, {"state_change": False}, format="json").status_code == 403


@pytest.mark.contract
class TestStickies:
    @pytest.mark.django_db
    def test_stickies_are_private_and_their_owner_deletes_them(self, workspace, setup):
        url = f"/api/workspaces/{workspace.slug}/stickies/"
        owner, other = client_for(setup["admin"]), client_for(setup["member"])
        sticky_id = owner.post(url, {"description_html": "<p>mine</p>"}, format="json").json()["id"]
        assert [row["id"] for row in other.get(url).json()["results"]] == []
        assert other.delete(f"{url}{sticky_id}/").status_code in (403, 404)
        assert owner.delete(f"{url}{sticky_id}/").status_code == 204
        assert not Sticky.objects.filter(pk=sticky_id).exists()


@pytest.mark.contract
class TestPrivateViews:
    """Views are private, like stickies: only the person who made one sees, edits or deletes it."""

    @pytest.mark.django_db
    def test_workspace_views_are_private_even_from_admins(self, workspace, setup):
        url = f"/api/workspaces/{workspace.slug}/views/"
        member, admin = client_for(setup["member"]), client_for(setup["admin"])
        view_id = member.post(url, {"name": "My view", "access": 1}, format="json").json()["id"]
        assert [row["id"] for row in member.get(url).json()] == [view_id]
        assert view_id not in [row["id"] for row in admin.get(url).json()]
        assert admin.get(f"{url}{view_id}/").status_code == 404
        assert admin.patch(f"{url}{view_id}/", {"name": "Taken"}, format="json").status_code in (403, 404)
        assert admin.delete(f"{url}{view_id}/").status_code in (403, 404)
        assert member.patch(f"{url}{view_id}/", {"name": "Renamed"}, format="json").status_code == 200
        assert member.delete(f"{url}{view_id}/").status_code == 204

    @pytest.mark.django_db
    def test_project_views_are_private_and_left_out_of_search(self, workspace, setup):
        project = setup["mine"]
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/views/"
        member, admin = client_for(setup["member"]), client_for(setup["admin"])
        view_id = member.post(url, {"name": "Sprint focus", "access": 1}, format="json").json()["id"]
        assert view_id not in [row["id"] for row in admin.get(url).json()]
        assert admin.delete(f"{url}{view_id}/").status_code in (403, 404)
        found = admin.get(
            f"/api/workspaces/{workspace.slug}/search/", {"search": "Sprint", "workspace_search": "true"}
        ).json()
        assert all(row["id"] != view_id for row in found["results"].get("issue_view", []))
        assert member.delete(f"{url}{view_id}/").status_code == 204
