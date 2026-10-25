"""Public API files: uploads and downloads stay inside the projects the caller is in; profile images stay personal."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import FileAsset, Project, ProjectMember, User, WorkspaceMember


def person(workspace, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"as-{uid}@eaglelionsystems.com", username=f"as_{uid}", first_name="A")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def storage():
    fake = mock.MagicMock()
    fake.generate_presigned_post.return_value = {"url": "https://files.test/upload", "fields": {}}
    fake.generate_presigned_url.return_value = "https://files.test/download"
    with mock.patch("plane.api.views.asset.S3Storage", return_value=fake):
        yield fake


@pytest.fixture
def setup(db, workspace, create_user, storage):
    project = Project.objects.create(name="Files", identifier="FIL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    owner = APIClient()
    owner.force_authenticate(user=create_user)
    asset = FileAsset.objects.create(
        attributes={"name": "plan.pdf", "type": "application/pdf", "size": 10},
        asset=f"{workspace.id}/plan.pdf",
        workspace=workspace,
        project=project,
        entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        is_uploaded=True,
        created_by=create_user,
    )
    return {
        "workspace": workspace,
        "project": project,
        "asset": asset,
        "owner": owner,
        "base": f"/api/v1/workspaces/{workspace.slug}/assets/",
    }


def upload(client, url, **body):
    return client.post(url, {"name": "spec.pdf", "type": "application/pdf", "size": 100, **body}, format="json")


@pytest.mark.contract
class TestProjectFiles:
    @pytest.mark.django_db
    def test_members_upload_mark_and_download(self, setup):
        created = upload(setup["owner"], setup["base"], project_id=str(setup["project"].id))
        assert created.status_code == 200, created.data
        asset_id = created.data["asset_id"]
        with mock.patch("plane.api.views.asset.get_asset_object_metadata.delay"):
            assert (
                setup["owner"].patch(f"{setup['base']}{asset_id}/", {"is_uploaded": True}, format="json").status_code
                == 204
            )
        download = setup["owner"].get(f"{setup['base']}{asset_id}/")
        assert download.status_code == 200 and download.data["asset_url"] == "https://files.test/download"

    @pytest.mark.django_db
    def test_people_outside_the_project_get_nothing(self, setup):
        _, colleague = person(setup["workspace"])
        url = f"{setup['base']}{setup['asset'].id}/"
        assert colleague.get(url).status_code == 404
        assert colleague.patch(url, {"is_uploaded": False}, format="json").status_code == 404
        refused = upload(colleague, setup["base"], project_id=str(setup["project"].id))
        assert refused.status_code == 403
        assert FileAsset.objects.filter(project=setup["project"]).count() == 1

    @pytest.mark.django_db
    def test_workspace_files_without_a_project(self, setup):
        _, colleague = person(setup["workspace"])
        assert upload(colleague, setup["base"]).status_code == 200

    @pytest.mark.django_db
    def test_bad_uploads(self, setup):
        assert upload(setup["owner"], setup["base"], type="application/x-msdownload").status_code == 400
        assert upload(setup["owner"], setup["base"], name="").status_code == 400
        assert upload(setup["owner"], setup["base"], size="lots").status_code == 400

    @pytest.mark.django_db
    def test_duplicate_external_ids_and_unfinished_uploads(self, setup):
        first = upload(setup["owner"], setup["base"], external_id="42", external_source="github")
        again = upload(setup["owner"], setup["base"], external_id="42", external_source="github")
        assert first.status_code == 200 and again.status_code == 409
        pending = setup["owner"].get(f"{setup['base']}{first.data['asset_id']}/")
        assert pending.status_code == 400
        assert setup["owner"].get(f"{setup['base']}{uuid4()}/").status_code == 404

    @pytest.mark.django_db
    def test_svg_downloads_as_an_attachment(self, setup, storage):
        FileAsset.objects.filter(pk=setup["asset"].pk).update(attributes={"name": "x.svg", "type": "image/svg+xml"})
        setup["owner"].get(f"{setup['base']}{setup['asset'].id}/")
        assert storage.generate_presigned_url.call_args.kwargs["disposition"] == "attachment"

    @pytest.mark.django_db
    def test_outsiders_of_the_workspace_are_refused(self, setup):
        stranger = User.objects.create(email="x@elsewhere.test", username="x_elsewhere")
        client = APIClient()
        client.force_authenticate(user=stranger)
        assert client.get(f"{setup['base']}{setup['asset'].id}/").status_code == 403
        assert upload(client, setup["base"]).status_code == 403


@pytest.mark.contract
class TestProfileImages:
    @pytest.mark.django_db
    def test_upload_finish_and_remove_my_avatar(self, setup, create_user):
        client = setup["owner"]
        created = client.post(
            "/api/v1/assets/user-assets/",
            {"name": "me.png", "type": "image/png", "size": 10, "entity_type": "USER_AVATAR"},
            format="json",
        )
        assert created.status_code == 200, created.data
        asset_id = created.data["asset_id"]
        with mock.patch("plane.api.views.asset.get_asset_object_metadata.delay"):
            assert client.patch(f"/api/v1/assets/user-assets/{asset_id}/", {}, format="json").status_code == 204
        assert client.delete(f"/api/v1/assets/user-assets/{asset_id}/").status_code == 204
        assert FileAsset.all_objects.get(pk=asset_id).is_deleted

    @pytest.mark.django_db
    def test_bad_profile_uploads(self, setup):
        client = setup["owner"]
        url = "/api/v1/assets/user-assets/"
        assert (
            client.post(
                url, {"name": "x", "type": "image/png", "entity_type": "PROJECT_COVER"}, format="json"
            ).status_code
            == 400
        )
        assert (
            client.post(
                url, {"name": "x", "type": "image/svg+xml", "entity_type": "USER_AVATAR"}, format="json"
            ).status_code
            == 400
        )

    @pytest.mark.django_db
    def test_no_one_touches_my_avatar(self, setup, create_user):
        mine = FileAsset.objects.create(
            attributes={"name": "me.png"}, asset="me.png", user=create_user, entity_type="USER_AVATAR"
        )
        _, other = person(setup["workspace"])
        assert other.delete(f"/api/v1/assets/user-assets/{mine.id}/").status_code == 404
        assert other.patch(f"/api/v1/assets/user-assets/{mine.id}/", {}, format="json").status_code == 404
        assert not FileAsset.objects.get(pk=mine.pk).is_deleted


@pytest.mark.contract
class TestServerProfileImages:
    """The same profile image flow, signed with the server's storage credentials."""

    @pytest.mark.django_db
    def test_upload_finish_and_remove_my_cover(self, setup, create_user):
        client = setup["owner"]
        created = client.post(
            "/api/v1/assets/user-assets/server/",
            {"name": "cover.png", "type": "image/png", "size": 10, "entity_type": "USER_COVER"},
            format="json",
        )
        assert created.status_code == 200, created.data
        asset_id = created.data["asset_id"]
        with mock.patch("plane.api.views.asset.get_asset_object_metadata.delay"):
            assert client.patch(f"/api/v1/assets/user-assets/{asset_id}/server/", {}, format="json").status_code == 204
        create_user.cover_image_asset_id = asset_id
        create_user.save()
        assert client.delete(f"/api/v1/assets/user-assets/{asset_id}/server/").status_code == 204
        create_user.refresh_from_db()
        assert create_user.cover_image_asset_id is None
        assert FileAsset.all_objects.get(pk=asset_id).is_deleted

    @pytest.mark.django_db
    def test_bad_uploads_and_other_peoples_images(self, setup, create_user):
        client = setup["owner"]
        url = "/api/v1/assets/user-assets/server/"
        image = {"name": "x.png", "type": "image/png", "entity_type": "USER_AVATAR"}
        assert client.post(url, {**image, "entity_type": "PROJECT_COVER"}, format="json").status_code == 400
        assert client.post(url, {**image, "type": "image/svg+xml"}, format="json").status_code == 400
        for size in ("lots", -1):
            assert client.post(url, {**image, "size": size}, format="json").status_code == 400
            assert client.post("/api/v1/assets/user-assets/", {**image, "size": size}, format="json").status_code == 400
        mine = FileAsset.objects.create(
            attributes={"name": "me.png"}, asset="me.png", user=create_user, entity_type="USER_AVATAR"
        )
        _, other = person(setup["workspace"])
        assert other.delete(f"/api/v1/assets/user-assets/{mine.id}/server/").status_code == 404
        assert other.patch(f"/api/v1/assets/user-assets/{mine.id}/server/", {}, format="json").status_code == 404
        assert not FileAsset.objects.get(pk=mine.pk).is_deleted


@pytest.mark.contract
class TestRemovingProfileImages:
    @pytest.mark.django_db
    def test_removing_a_cover_or_an_avatar_clears_it_from_the_profile(self, setup, create_user):
        cover = FileAsset.objects.create(
            attributes={"name": "c.png"}, asset="c.png", user=create_user, entity_type="USER_COVER"
        )
        avatar = FileAsset.objects.create(
            attributes={"name": "a.png"}, asset="a.png", user=create_user, entity_type="USER_AVATAR"
        )
        User.objects.filter(pk=create_user.pk).update(cover_image_asset=cover, avatar_asset=avatar)
        client = setup["owner"]
        assert client.delete(f"/api/v1/assets/user-assets/{cover.id}/").status_code == 204
        assert client.delete(f"/api/v1/assets/user-assets/{avatar.id}/server/").status_code == 204
        user = User.objects.get(pk=create_user.pk)
        assert user.cover_image_asset_id is None and user.avatar_asset_id is None
        assert FileAsset.all_objects.get(pk=cover.pk).is_deleted and FileAsset.all_objects.get(pk=avatar.pk).is_deleted

    @pytest.mark.django_db
    def test_removing_a_cover_with_the_server_route(self, setup, create_user):
        cover = FileAsset.objects.create(
            attributes={"name": "c.png"}, asset="c2.png", user=create_user, entity_type="USER_COVER"
        )
        User.objects.filter(pk=create_user.pk).update(cover_image_asset=cover)
        assert setup["owner"].delete(f"/api/v1/assets/user-assets/{cover.id}/server/").status_code == 204
        assert User.objects.get(pk=create_user.pk).cover_image_asset_id is None
