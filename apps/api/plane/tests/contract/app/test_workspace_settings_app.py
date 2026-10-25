"""Workspaces: creating (Super Admin only, checked names), renaming and deleting (admins), slugs, themes, exports."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import IssueActivity, Issue, Profile, Project, ProjectMember, State, User, Workspace
from plane.db.models import WorkspaceMember, WorkspaceTheme
from plane.license.models import Instance, InstanceAdmin


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    cache.clear()
    yield
    cache.clear()


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def member(workspace, role=15):
    uid = uuid4().hex[:6]
    user = User.objects.create(email=f"ws-{uid}@eaglelionsystems.com", username=f"ws_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


@pytest.fixture
def super_admin(db, workspace):
    instance = Instance.objects.first() or Instance.objects.create(
        instance_name="Test", instance_id=uuid4().hex, current_version="1", last_checked_at=timezone.now()
    )
    user = member(workspace, role=20)
    InstanceAdmin.objects.create(user=user, role=20, instance=instance)
    return client_for(user)


@pytest.mark.contract
class TestCreatingWorkspaces:
    @pytest.mark.django_db
    def test_checked_names_and_slugs(self, super_admin):
        url = "/api/workspaces/"
        assert super_admin.post(url, {"name": "", "slug": "x"}, format="json").status_code == 400
        assert super_admin.post(url, {"name": "N" * 81, "slug": "long-name"}, format="json").status_code == 400
        assert (
            super_admin.post(url, {"name": "Visit evil.example.com", "slug": "evil"}, format="json").status_code == 400
        )
        with mock.patch("plane.app.views.workspace.base.workspace_seed.delay"):
            created = super_admin.post(url, {"name": "Finance", "slug": "finance-team"}, format="json")
            assert created.status_code == 201, created.data
            again = super_admin.post(url, {"name": "Finance 2", "slug": "finance-team"}, format="json")
        assert again.status_code in (400, 409)
        assert Workspace.objects.filter(slug="finance-team").count() == 1

    @pytest.mark.django_db
    def test_creation_can_be_switched_off(self, super_admin):
        with mock.patch("plane.app.views.workspace.base.get_configuration_value", return_value=("1",)):
            response = super_admin.post("/api/workspaces/", {"name": "Off", "slug": "off-ws"}, format="json")
        assert response.status_code == 403

    @pytest.mark.django_db
    def test_slug_check(self, db, workspace, create_user):
        client = client_for(create_user)
        url = "/api/workspace-slug-check/"
        assert client.get(url).status_code == 400
        assert client.get(url, {"slug": workspace.slug}).data == {"status": False}
        assert client.get(url, {"slug": "free-slug-123"}).data == {"status": True}


@pytest.mark.contract
class TestChangingWorkspaces:
    @pytest.mark.django_db
    def test_list_rename_and_delete(self, db, workspace, create_user):
        admin = client_for(create_user)
        colleague = client_for(member(workspace))
        assert workspace.slug in str(admin.get("/api/workspaces/").data)
        mine = admin.get("/api/users/me/workspaces/", {"fields": "id,slug"})
        assert mine.status_code == 200 and [w["slug"] for w in mine.data] == [workspace.slug]
        url = f"/api/workspaces/{workspace.slug}/"
        assert colleague.patch(url, {"name": "Taken over"}, format="json").status_code == 403
        assert admin.patch(url, {"name": "Renamed"}, format="json").status_code == 200
        Profile.objects.update_or_create(user=create_user, defaults={"last_workspace_id": workspace.id})
        assert colleague.delete(url).status_code == 403
        assert admin.delete(url).status_code == 204
        assert Profile.objects.get(user=create_user).last_workspace_id is None

    @pytest.mark.django_db
    def test_themes_are_for_admins_and_members(self, db, workspace, create_user):
        url = f"/api/workspaces/{workspace.slug}/workspace-themes/"
        theme = {"name": "Night", "colors": {"primary": "#000000"}}
        assert client_for(member(workspace, role=5)).post(url, theme, format="json").status_code == 403
        assert client_for(member(workspace)).post(url, {**theme, "name": "Day"}, format="json").status_code == 201
        created = client_for(create_user).post(url, theme, format="json")
        assert created.status_code == 201, created.data
        assert WorkspaceTheme.objects.filter(workspace=workspace, name="Night").exists()
        assert client_for(create_user).get(url).status_code == 200
        assert client_for(create_user).post(url, {"colors": "x"}, format="json").status_code == 400


@pytest.mark.contract
class TestActivityExport:
    @pytest.mark.django_db
    def test_csv_of_a_members_day(self, db, workspace, create_user):
        project = Project.objects.create(name="P", identifier="PEX", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
        state = State.objects.create(name="T", project=project, workspace=workspace, group="started")
        issue = Issue.objects.create(name="Work", project=project, state=state)
        IssueActivity.objects.create(
            issue=issue,
            project=project,
            workspace=workspace,
            actor=create_user,
            verb="updated",
            field="name",
            old_value="Old",
            new_value="=cmd|' /C calc'!A0",
        )
        url = f"/api/workspaces/{workspace.slug}/user-activity/{create_user.id}/export/"
        client = client_for(create_user)
        assert client.post(url, {}, format="json").status_code == 400
        response = client.post(url, {"date": timezone.now().date().isoformat()}, format="json")
        assert response.status_code == 200 and response["Content-Type"] == "text/csv"
        body = response.content.decode()
        assert "Old" in body and '"=cmd' not in body  # spreadsheet formulas are neutralised
