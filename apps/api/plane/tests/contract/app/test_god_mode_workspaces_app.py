"""Super Admin workspaces: listing and searching, the slug check, creating one, and entering any workspace (logged)."""

import uuid

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import User, Workspace, WorkspaceActivityLog, WorkspaceMember
from plane.license.models import Instance, InstanceAdmin


@pytest.fixture
def god(db, create_user):
    Instance.objects.all().delete()
    instance = Instance.objects.create(
        instance_name="T", instance_id=uuid.uuid4().hex, current_version="1", last_checked_at=timezone.now()
    )
    InstanceAdmin.objects.create(user=create_user, instance=instance, role=20)
    client = APIClient()
    client.force_authenticate(user=create_user)
    return client


def other_workspace(name="Finance", slug="finance"):
    uid = uuid.uuid4().hex[:6]
    owner = User.objects.create(email=f"o-{uid}@eaglelionsystems.com", username=f"o_{uid}")
    workspace = Workspace.objects.create(name=name, slug=slug, owner=owner)
    WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20)
    return workspace


@pytest.mark.contract
class TestGodModeWorkspaces:
    @pytest.mark.django_db
    def test_listing_and_search(self, god, workspace):
        other_workspace()
        listed = god.get("/api/instances/workspaces/")
        assert listed.status_code == 200
        names = {row["name"] for row in listed.data["results"]}
        assert {"Finance", workspace.name} <= names
        found = god.get("/api/instances/workspaces/", {"search": "fin"})
        assert [row["name"] for row in found.data["results"]] == ["Finance"]
        assert found.data["results"][0]["total_members"] == 1

    @pytest.mark.django_db
    def test_slug_check(self, god, workspace):
        url = "/api/instances/workspace-slug-check/"
        assert god.get(url, {"slug": workspace.slug.upper()}).data["status"] is False
        assert god.get(url, {"slug": "brand-new"}).data["status"] is True
        assert god.get(url).status_code == 400

    @pytest.mark.django_db
    def test_creating_a_workspace(self, god, create_user):
        created = god.post("/api/instances/workspaces/", {"name": "Ops", "slug": "ops-team"}, format="json")
        assert created.status_code == 201, created.data
        assert WorkspaceMember.objects.get(workspace__slug="ops-team", member=create_user).role == 20
        assert god.post("/api/instances/workspaces/", {"name": "Ops"}, format="json").status_code == 400
        too_long = god.post("/api/instances/workspaces/", {"name": "x" * 81, "slug": "long"}, format="json")
        assert too_long.status_code == 400
        assert god.post(
            "/api/instances/workspaces/", {"name": "Ops", "slug": "ops-team"}, format="json"
        ).status_code in (
            400,
            409,
        )

    @pytest.mark.django_db
    def test_entering_any_workspace_makes_you_admin_and_is_logged(self, god, create_user):
        workspace = other_workspace("Legal", "legal")
        response = god.post(f"/api/instances/workspaces/{workspace.id}/enter/")
        assert response.status_code == 200 and response.data["slug"] == "legal"
        assert WorkspaceMember.objects.get(workspace=workspace, member=create_user).role == 20
        entry = WorkspaceActivityLog.objects.get(workspace=workspace, verb="super-admin-entered")
        assert entry.actor_id == create_user.id
        # a removed or lowered membership is restored to admin
        WorkspaceMember.objects.filter(workspace=workspace, member=create_user).update(role=5, is_active=False)
        god.post(f"/api/instances/workspaces/{workspace.id}/enter/")
        member = WorkspaceMember.objects.get(workspace=workspace, member=create_user)
        assert member.role == 20 and member.is_active
        assert god.post(f"/api/instances/workspaces/{uuid.uuid4()}/enter/").status_code == 404

    @pytest.mark.django_db
    def test_only_instance_admins(self, db, workspace):
        uid = uuid.uuid4().hex[:6]
        user = User.objects.create(email=f"n-{uid}@eaglelionsystems.com", username=f"n_{uid}")
        client = APIClient()
        client.force_authenticate(user=user)
        assert client.get("/api/instances/workspaces/").status_code == 403
        assert client.post(f"/api/instances/workspaces/{workspace.id}/enter/").status_code == 403
        assert not WorkspaceMember.objects.filter(workspace=workspace, member=user).exists()
