"""Contract tests: a workspace admin sets, replaces or removes another member's profile picture."""

import uuid
from unittest import mock

import pytest
from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import FileAsset, User, UserAuditLog, Workspace, WorkspaceMember

ADMIN, MEMBER, GUEST = 20, 15, 5


@pytest.fixture(autouse=True)
def _isolate(db):
    cache.delete_pattern("throttle_*")
    with (
        mock.patch(
            "plane.app.views.workspace.member_avatar.S3Storage.generate_presigned_post",
            return_value={"url": "http://minio/upload", "fields": {"key": "k"}},
        ),
        mock.patch("plane.app.views.workspace.member_avatar.get_asset_object_metadata.delay"),
    ):
        yield
    cache.delete_pattern("throttle_*")


def make_user(prefix):
    uid = uuid.uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )


def client_for(user):
    client = APIClient()
    client.force_login(user)
    return client


def make_workspace(owner):
    workspace = Workspace.objects.create(name="WS", owner=owner, slug=f"ws-{uuid.uuid4().hex[:6]}")
    WorkspaceMember.objects.create(workspace=workspace, member=owner, role=ADMIN)
    return workspace


@pytest.fixture
def team(db):
    owner = make_user("owner")
    workspace = make_workspace(owner)
    admin = make_user("admin")
    WorkspaceMember.objects.create(workspace=workspace, member=admin, role=ADMIN)
    member = make_user("member")
    target = WorkspaceMember.objects.create(workspace=workspace, member=member, role=MEMBER)
    return {"workspace": workspace, "admin": admin, "member": member, "target": target}


def base_url(workspace, workspace_member):
    return f"/api/workspaces/{workspace.slug}/members/{workspace_member.id}/avatar/"


def upload(client, workspace, workspace_member):
    response = client.post(
        base_url(workspace, workspace_member), {"name": "me.png", "type": "image/png", "size": 1234}, format="json"
    )
    assert response.status_code == status.HTTP_200_OK, response.data
    asset_id = response.data["asset_id"]
    done = client.patch(f"{base_url(workspace, workspace_member)}{asset_id}/", {}, format="json")
    return asset_id, done


@pytest.mark.contract
class TestAdminChangesMemberAvatar:
    def test_admin_uploads_picture_for_member(self, team):
        workspace, admin, member, target = team["workspace"], team["admin"], team["member"], team["target"]

        asset_id, response = upload(client_for(admin), workspace, target)

        assert response.status_code == status.HTTP_200_OK, response.data
        member.refresh_from_db()
        assert str(member.avatar_asset_id) == asset_id
        assert response.data["avatar_url"] == f"/api/assets/v2/static/{asset_id}/"
        asset = FileAsset.objects.get(id=asset_id)
        assert asset.user_id == member.id
        assert asset.created_by_id == admin.id
        assert asset.workspace_id == workspace.id
        assert asset.is_uploaded
        assert asset.entity_type == FileAsset.EntityTypeContext.USER_AVATAR
        log = UserAuditLog.objects.get(action=UserAuditLog.Action.MEMBER_AVATAR_CHANGED)
        assert log.actor_id == admin.id
        assert log.target_user_id == member.id
        assert log.workspace_id == workspace.id
        assert log.metadata["asset_id"] == asset_id

    def test_replacing_retires_the_old_picture(self, team):
        workspace, admin, member, target = team["workspace"], team["admin"], team["member"], team["target"]
        client = client_for(admin)
        first_id, _ = upload(client, workspace, target)

        second_id, response = upload(client, workspace, target)

        assert response.status_code == status.HTTP_200_OK
        member.refresh_from_db()
        assert str(member.avatar_asset_id) == second_id
        assert FileAsset.all_objects.get(id=first_id).is_deleted
        assert UserAuditLog.objects.filter(action=UserAuditLog.Action.MEMBER_AVATAR_CHANGED).count() == 2

    def test_admin_removes_picture(self, team):
        workspace, admin, member, target = team["workspace"], team["admin"], team["member"], team["target"]
        client = client_for(admin)
        asset_id, _ = upload(client, workspace, target)

        response = client.delete(base_url(workspace, target))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        member.refresh_from_db()
        assert member.avatar_asset_id is None
        assert member.avatar == ""
        assert FileAsset.all_objects.get(id=asset_id).is_deleted
        log = UserAuditLog.objects.get(action=UserAuditLog.Action.MEMBER_AVATAR_REMOVED)
        assert log.actor_id == admin.id and log.target_user_id == member.id

    def test_rejects_non_image(self, team):
        response = client_for(team["admin"]).post(
            base_url(team["workspace"], team["target"]),
            {"name": "x.svg", "type": "image/svg+xml", "size": 10},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize("role", [MEMBER, GUEST])
    def test_non_admin_is_refused(self, team, role):
        workspace, member, target = team["workspace"], team["member"], team["target"]
        other = make_user("other")
        WorkspaceMember.objects.create(workspace=workspace, member=other, role=role)
        client = client_for(other)

        assert (
            client.post(
                base_url(workspace, target), {"name": "a.png", "type": "image/png", "size": 1}, format="json"
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert client.delete(base_url(workspace, target)).status_code == status.HTTP_403_FORBIDDEN
        asset = FileAsset.objects.create(
            asset="k", user=member, workspace=workspace, entity_type=FileAsset.EntityTypeContext.USER_AVATAR
        )
        assert (
            client.patch(f"{base_url(workspace, target)}{asset.id}/", {}, format="json").status_code
            == status.HTTP_403_FORBIDDEN
        )
        member.refresh_from_db()
        assert member.avatar_asset_id is None
        assert not UserAuditLog.objects.exists()

    def test_admin_of_another_workspace_is_refused(self, team):
        outsider_admin = make_user("outsider")
        make_workspace(outsider_admin)
        response = client_for(outsider_admin).delete(base_url(team["workspace"], team["target"]))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_member_of_another_workspace_is_not_found(self, team):
        """An admin can't reach a member of another workspace through their own workspace's URL."""
        other_owner = make_user("otherowner")
        other_workspace = make_workspace(other_owner)
        stranger = WorkspaceMember.objects.create(workspace=other_workspace, member=make_user("s"), role=MEMBER)
        response = client_for(team["admin"]).post(
            base_url(team["workspace"], stranger), {"name": "a.png", "type": "image/png", "size": 1}, format="json"
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_patch_needs_an_upload_for_that_member(self, team):
        """An admin can't attach a file uploaded for someone else (e.g. their own picture) to the member."""
        workspace, admin, member, target = team["workspace"], team["admin"], team["member"], team["target"]
        own = FileAsset.objects.create(
            asset="k", user=admin, workspace=workspace, entity_type=FileAsset.EntityTypeContext.USER_AVATAR
        )
        response = client_for(admin).patch(f"{base_url(workspace, target)}{own.id}/", {}, format="json")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        member.refresh_from_db()
        assert member.avatar_asset_id is None

    def test_owner_picture_cannot_be_changed_by_admin(self, team):
        workspace = team["workspace"]
        owner_membership = WorkspaceMember.objects.get(workspace=workspace, member=workspace.owner)
        response = client_for(team["admin"]).delete(base_url(workspace, owner_membership))
        assert response.status_code == status.HTTP_400_BAD_REQUEST
