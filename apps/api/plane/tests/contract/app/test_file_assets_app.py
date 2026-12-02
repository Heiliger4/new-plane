"""
Uploaded files (plane.app.views.asset.v2): who may upload, view, download, copy, delete and restore them.
Files of a project are only reachable by that project's members.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import FileAsset, Issue, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture(autouse=True)
def no_storage_calls():
    """Signing URLs needs no network; copying and reading object metadata would, so they are stubbed."""
    with (
        mock.patch("plane.app.views.asset.v2.S3Storage.copy_object") as copy,
        mock.patch("plane.app.views.asset.v2.get_asset_object_metadata.delay"),
    ):
        yield copy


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
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Files", identifier="FIL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    issue = Issue.objects.create(name="With files", project=project, state=state)
    member = make_user("member")
    outsider = make_user("outsider")
    for user in (member, outsider):
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=member, role=15, is_active=True)
    attachment = FileAsset.objects.create(
        attributes={"name": "secret.pdf", "type": "application/pdf", "size": 10},
        asset=f"{workspace.id}/{uuid4().hex}-secret.pdf",
        workspace=workspace,
        project=project,
        issue=issue,
        entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        is_uploaded=True,
    )
    return {"project": project, "issue": issue, "member": member, "outsider": outsider, "attachment": attachment}


def ws(workspace, path=""):
    return f"/api/assets/v2/workspaces/{workspace.slug}/{path}"


@pytest.mark.contract
class TestUserFiles:
    @pytest.mark.django_db
    def test_avatar_upload_confirm_and_delete(self, session_client, create_user):
        response = session_client.post(
            "/api/assets/v2/user-assets/",
            {"name": "me.png", "type": "image/png", "size": 1000, "entity_type": "USER_AVATAR"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["upload_data"]["url"]
        asset_id = response.data["asset_id"]

        assert session_client.patch(f"/api/assets/v2/user-assets/{asset_id}/", {}, format="json").status_code == 204
        create_user.refresh_from_db()
        assert str(create_user.avatar_asset_id) == asset_id

        # a new avatar replaces the old one
        second = session_client.post(
            "/api/assets/v2/user-assets/",
            {"name": "me2.png", "type": "image/png", "size": 1000, "entity_type": "USER_AVATAR"},
            format="json",
        ).data["asset_id"]
        session_client.patch(f"/api/assets/v2/user-assets/{second}/", {}, format="json")
        assert FileAsset.all_objects.get(pk=asset_id).is_deleted is True

        assert session_client.delete(f"/api/assets/v2/user-assets/{second}/").status_code == 204
        create_user.refresh_from_db()
        assert create_user.avatar_asset_id is None

    @pytest.mark.django_db
    def test_cover_upload(self, session_client, create_user):
        asset_id = session_client.post(
            "/api/assets/v2/user-assets/",
            {"name": "cover.jpg", "type": "image/jpeg", "size": 1000, "entity_type": "USER_COVER"},
            format="json",
        ).data["asset_id"]
        session_client.patch(f"/api/assets/v2/user-assets/{asset_id}/", {}, format="json")
        create_user.refresh_from_db()
        assert str(create_user.cover_image_asset_id) == asset_id
        # a new cover replaces the old one, which is removed
        newer = session_client.post(
            "/api/assets/v2/user-assets/",
            {"name": "cover2.jpg", "type": "image/jpeg", "size": 1000, "entity_type": "USER_COVER"},
            format="json",
        ).data["asset_id"]
        session_client.patch(f"/api/assets/v2/user-assets/{newer}/", {}, format="json")
        create_user.refresh_from_db()
        assert str(create_user.cover_image_asset_id) == newer
        assert FileAsset.all_objects.get(pk=asset_id).is_deleted
        assert session_client.delete(f"/api/assets/v2/user-assets/{newer}/").status_code == 204

    @pytest.mark.django_db
    def test_only_images_for_the_profile(self, session_client):
        bad_type = session_client.post(
            "/api/assets/v2/user-assets/",
            {"name": "x.svg", "type": "image/svg+xml", "entity_type": "USER_AVATAR"},
            format="json",
        )
        assert bad_type.status_code == status.HTTP_400_BAD_REQUEST
        bad_entity = session_client.post(
            "/api/assets/v2/user-assets/",
            {"name": "x.png", "type": "image/png", "entity_type": "ISSUE_ATTACHMENT"},
            format="json",
        )
        assert bad_entity.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestWorkspaceFiles:
    @pytest.mark.django_db
    def test_upload_confirm_view_delete_and_restore(self, session_client, workspace, setup):
        response = session_client.post(
            ws(workspace),
            {
                "name": "shot.png",
                "type": "image/png",
                "size": 100,
                "entity_type": "ISSUE_DESCRIPTION",
                "entity_identifier": str(setup["issue"].id),
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        asset_id = response.data["asset_id"]
        # not uploaded yet: nothing to view
        assert session_client.get(ws(workspace, f"{asset_id}/")).status_code == status.HTTP_404_NOT_FOUND
        assert session_client.patch(ws(workspace, f"{asset_id}/"), {}, format="json").status_code == 204
        viewed = session_client.get(ws(workspace, f"{asset_id}/"))
        assert viewed.status_code == status.HTTP_302_FOUND and "X-Amz-Signature" in viewed["Location"]
        check = session_client.get(ws(workspace, f"check/{asset_id}/"))
        assert check.data == {"exists": True}
        assert session_client.delete(ws(workspace, f"{asset_id}/")).status_code == 204
        assert session_client.get(ws(workspace, f"check/{asset_id}/")).data == {"exists": False}
        assert session_client.post(ws(workspace, f"restore/{asset_id}/")).status_code == 204
        assert FileAsset.objects.get(pk=asset_id).is_deleted is False

    @pytest.mark.django_db
    def test_workspace_logo_is_for_admins(self, session_client, workspace, setup):
        body = {
            "name": "logo.png",
            "type": "image/png",
            "size": 100,
            "entity_type": "WORKSPACE_LOGO",
            "entity_identifier": str(workspace.id),
        }
        assert client_for(setup["member"]).post(ws(workspace), body, format="json").status_code == 403
        response = session_client.post(ws(workspace), body, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert (
            session_client.patch(ws(workspace, f"{response.data['asset_id']}/"), {}, format="json").status_code == 204
        )
        workspace.refresh_from_db()
        assert str(workspace.logo_asset_id) == response.data["asset_id"]

    @pytest.mark.django_db
    def test_project_logo_rules(self, session_client, workspace, setup):
        body = {"type": "image/x-icon", "entity_type": "PROJECT_LOGO"}
        assert session_client.post(ws(workspace), {**body, "name": "logo.png"}, format="json").status_code == 400
        too_big = {**body, "name": "logo.ico", "size": 300 * 1024}
        assert session_client.post(ws(workspace), too_big, format="json").status_code == 400
        assert (
            session_client.post(ws(workspace), {**body, "name": "logo.ico", "size": 1000}, format="json").status_code
            == 200
        )

    @pytest.mark.django_db
    def test_bad_type_and_entity(self, session_client, workspace):
        bad_entity = {"name": "x.png", "type": "image/png", "entity_type": "NOPE"}
        assert session_client.post(ws(workspace), bad_entity, format="json").status_code == 400
        bad_type = {"name": "x.exe", "type": "application/x-msdownload", "entity_type": "PROJECT_COVER"}
        assert session_client.post(ws(workspace), bad_type, format="json").status_code == 400


@pytest.mark.contract
class TestProjectFilesStayInTheProject:
    """A workspace member outside the project can't reach the project's files, whatever the endpoint."""

    @pytest.mark.django_db
    def test_view_confirm_and_delete(self, workspace, setup):
        outsider = client_for(setup["outsider"])
        asset_id = setup["attachment"].id
        assert outsider.get(ws(workspace, f"{asset_id}/")).status_code == status.HTTP_403_FORBIDDEN
        assert outsider.patch(ws(workspace, f"{asset_id}/"), {}, format="json").status_code == status.HTTP_403_FORBIDDEN
        assert outsider.delete(ws(workspace, f"{asset_id}/")).status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_download(self, workspace, setup):
        url = ws(workspace, f"download/{setup['attachment'].id}/")
        assert client_for(setup["outsider"]).get(url).status_code == status.HTTP_403_FORBIDDEN
        response = client_for(setup["member"]).get(url)
        assert response.status_code == status.HTTP_302_FOUND
        assert "attachment" in response["Location"]

    @pytest.mark.django_db
    def test_restore(self, workspace, setup):
        FileAsset.objects.filter(pk=setup["attachment"].pk).update(is_deleted=True)
        url = ws(workspace, f"restore/{setup['attachment'].id}/")
        assert client_for(setup["outsider"]).post(url).status_code == status.HTTP_403_FORBIDDEN
        assert client_for(setup["member"]).post(url).status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_copy(self, workspace, setup, no_storage_calls):
        url = ws(workspace, f"duplicate-assets/{setup['attachment'].id}/")
        body = {"entity_type": "ISSUE_DESCRIPTION", "entity_id": str(setup["issue"].id)}
        # copying a file from a project you aren't in, even to no project
        assert client_for(setup["outsider"]).post(url, body, format="json").status_code == status.HTTP_403_FORBIDDEN
        # or into a project you aren't in
        mine = Project.objects.create(name="Mine", identifier="MIN", workspace=workspace)
        response = client_for(setup["outsider"]).post(url, {**body, "project_id": str(mine.id)}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not no_storage_calls.called

        response = client_for(setup["member"]).post(
            url, {**body, "project_id": str(setup["project"].id)}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert FileAsset.objects.get(pk=response.data["asset_id"]).is_uploaded is True
        assert no_storage_calls.called

    @pytest.mark.django_db
    def test_copy_checks_input(self, session_client, workspace, setup):
        url = ws(workspace, f"duplicate-assets/{setup['attachment'].id}/")
        assert session_client.post(url, {"entity_type": "NOPE"}, format="json").status_code == 400
        missing = session_client.post(
            url, {"entity_type": "ISSUE_DESCRIPTION", "project_id": str(uuid4())}, format="json"
        )
        assert missing.status_code == status.HTTP_404_NOT_FOUND
        gone = ws(workspace, f"duplicate-assets/{uuid4()}/")
        assert session_client.post(gone, {"entity_type": "ISSUE_DESCRIPTION"}, format="json").status_code == 404


@pytest.mark.contract
class TestProjectFileEndpoints:
    @pytest.mark.django_db
    def test_upload_confirm_view_link_and_delete(self, session_client, workspace, setup):
        base = ws(workspace, f"projects/{setup['project'].id}/")
        response = session_client.post(
            base,
            {"name": "a.png", "type": "image/png", "size": 100, "entity_type": "ISSUE_DESCRIPTION"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        asset_id = response.data["asset_id"]
        assert session_client.get(f"{base}{asset_id}/").status_code == status.HTTP_404_NOT_FOUND
        assert (
            session_client.patch(f"{base}{asset_id}/", {"attributes": {"name": "a.png"}}, format="json").status_code
            == 204
        )
        FileAsset.objects.filter(pk=asset_id).update(is_uploaded=True)
        assert session_client.get(f"{base}{asset_id}/").status_code == status.HTTP_302_FOUND

        bulk = f"{base}{setup['issue'].id}/bulk/"
        assert session_client.post(bulk, {"asset_ids": []}, format="json").status_code == 400
        assert session_client.post(bulk, {"asset_ids": [asset_id]}, format="json").status_code == 204
        assert str(FileAsset.objects.get(pk=asset_id).issue_id) == str(setup["issue"].id)

        download = ws(workspace, f"projects/{setup['project'].id}/download/{asset_id}/")
        assert session_client.get(download).status_code == status.HTTP_302_FOUND
        assert session_client.delete(f"{base}{asset_id}/").status_code == 204

    @pytest.mark.django_db
    def test_project_cover_by_bulk_link(self, session_client, workspace, setup):
        base = ws(workspace, f"projects/{setup['project'].id}/")
        created = session_client.post(
            base, {"name": "c.png", "type": "image/png", "size": 100, "entity_type": "PROJECT_COVER"}, format="json"
        )
        assert created.status_code == status.HTTP_200_OK, (created.status_code, created.data)
        asset_id = created.data["asset_id"]
        response = session_client.post(f"{base}{setup['project'].id}/bulk/", {"asset_ids": [asset_id]}, format="json")
        assert response.status_code == 204
        setup["project"].refresh_from_db()
        assert str(setup["project"].cover_image_asset_id) == asset_id

    @pytest.mark.django_db
    def test_outsiders_are_refused(self, workspace, setup):
        base = ws(workspace, f"projects/{setup['project'].id}/")
        outsider = client_for(setup["outsider"])
        assert (
            outsider.post(
                base, {"name": "a.png", "type": "image/png", "entity_type": "ISSUE_DESCRIPTION"}, format="json"
            ).status_code
            == 403
        )
        assert (
            outsider.get(
                ws(workspace, f"projects/{setup['project'].id}/download/{setup['attachment'].id}/")
            ).status_code
            == 403
        )


@pytest.mark.contract
class TestPublicStaticFiles:
    @pytest.mark.django_db
    def test_only_profile_and_branding_images_are_public(self, workspace, setup):
        public = FileAsset.objects.create(
            attributes={"name": "logo.png", "type": "image/png"},
            asset="x/logo.png",
            workspace=workspace,
            entity_type=FileAsset.EntityTypeContext.WORKSPACE_LOGO,
            is_uploaded=True,
        )
        anonymous = APIClient()
        response = anonymous.get(f"/api/assets/v2/static/{public.id}/")
        assert response.status_code == status.HTTP_302_FOUND and "inline" in response["Location"]
        private = anonymous.get(f"/api/assets/v2/static/{setup['attachment'].id}/")
        assert private.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_script_capable_images_are_downloaded_not_shown(self, workspace):
        svg = FileAsset.objects.create(
            attributes={"name": "logo.svg", "type": "image/svg+xml"},
            asset="x/logo.svg",
            workspace=workspace,
            entity_type=FileAsset.EntityTypeContext.PROJECT_LOGO,
            is_uploaded=True,
        )
        response = APIClient().get(f"/api/assets/v2/static/{svg.id}/")
        assert response.status_code == status.HTTP_302_FOUND and "attachment" in response["Location"]

    @pytest.mark.django_db
    @pytest.mark.parametrize("mime,downloaded", [("image/png", False), ("image/svg+xml", True)])
    def test_the_bytes_for_a_page_pdf(self, workspace, mime, downloaded):
        """?content=1 returns the logo itself (a page's PDF draws it); an SVG only ever as a download."""
        logo = FileAsset.objects.create(
            attributes={"name": "logo", "type": mime},
            asset="x/logo",
            workspace=workspace,
            entity_type=FileAsset.EntityTypeContext.WORKSPACE_LOGO,
            is_uploaded=True,
        )
        stored = {"Body": mock.Mock(read=lambda: b"logo-bytes"), "ContentType": mime, "ContentLength": 10}
        with mock.patch("plane.app.views.asset.v2.S3Storage") as storage:
            storage.return_value.s3_client.get_object.return_value = stored
            response = APIClient().get(f"/api/assets/v2/static/{logo.id}/?content=1")
        assert response.status_code == status.HTTP_200_OK
        assert response.content == b"logo-bytes"
        assert (response.get("Content-Disposition") == "attachment") is downloaded

    @pytest.mark.django_db
    def test_files_not_uploaded_yet(self, workspace):
        pending = FileAsset.objects.create(
            attributes={"name": "a.png", "type": "image/png"},
            asset="x/a.png",
            workspace=workspace,
            entity_type=FileAsset.EntityTypeContext.USER_AVATAR,
            is_uploaded=False,
        )
        assert APIClient().get(f"/api/assets/v2/static/{pending.id}/").status_code == status.HTTP_404_NOT_FOUND


def legacy(workspace, asset, path=""):
    key = str(asset.asset).split("/", 1)[1]
    return f"/api/workspaces/file-assets/{workspace.id}/{key}/{path}"


@pytest.mark.contract
class TestOldFileEndpoints:
    """The older file routes (still used to remove and restore files) follow the same project rule."""

    @pytest.mark.django_db
    def test_project_members_read_remove_and_restore(self, setup, workspace):
        client = client_for(setup["member"])
        attachment = setup["attachment"]
        read = client.get(legacy(workspace, attachment))
        assert read.status_code == 200 and read.data["status"] is True
        assert client.delete(legacy(workspace, attachment)).status_code == 204
        assert FileAsset.all_objects.get(pk=attachment.pk).is_deleted
        assert client.post(legacy(workspace, attachment, "restore/")).status_code == 204
        assert not FileAsset.objects.get(pk=attachment.pk).is_deleted

    @pytest.mark.django_db
    def test_people_outside_the_project_get_nothing(self, setup, workspace):
        client = client_for(setup["outsider"])
        attachment = setup["attachment"]
        assert client.get(legacy(workspace, attachment)).data["status"] is False
        assert client.delete(legacy(workspace, attachment)).status_code == 404
        assert client.post(legacy(workspace, attachment, "restore/")).status_code == 404
        assert not FileAsset.objects.get(pk=attachment.pk).is_deleted

    @pytest.mark.django_db
    def test_strangers_are_refused(self, setup, workspace):
        stranger = make_user("stranger")
        assert client_for(stranger).get(legacy(workspace, setup["attachment"])).status_code == 403


def attachments(workspace, setup, version="v2", path=""):
    project, issue = setup["project"].id, setup["issue"].id
    if version == "v2":
        return f"/api/assets/v2/workspaces/{workspace.slug}/projects/{project}/issues/{issue}/attachments/{path}"
    return f"/api/workspaces/{workspace.slug}/projects/{project}/issues/{issue}/issue-attachments/{path}"


@pytest.mark.contract
class TestWorkItemAttachments:
    @pytest.fixture(autouse=True)
    def quiet(self):
        with (
            mock.patch("plane.app.views.issue.attachment.issue_activity.delay"),
            mock.patch("plane.app.views.issue.attachment.get_asset_object_metadata.delay"),
        ):
            yield

    @pytest.mark.django_db
    def test_upload_finish_list_download_and_remove(self, setup, workspace):
        client = client_for(setup["member"])
        created = client.post(
            attachments(workspace, setup), {"name": "plan.pdf", "type": "application/pdf", "size": 100}, format="json"
        )
        assert created.status_code == 200, created.data
        asset_id = created.data["asset_id"]
        assert client.patch(attachments(workspace, setup, path=f"{asset_id}/"), {}, format="json").status_code == 204
        listed = client.get(attachments(workspace, setup))
        assert str(asset_id) in str(listed.data)
        download = client.get(attachments(workspace, setup, path=f"{asset_id}/"))
        assert download.status_code == 302
        # members delete only what they uploaded; admins delete anything
        assert client.delete(attachments(workspace, setup, path=f"{setup['attachment'].id}/")).status_code == 403
        assert client.delete(attachments(workspace, setup, path=f"{asset_id}/")).status_code == 204
        old_list = client.get(attachments(workspace, setup, version="v1"))
        assert old_list.status_code == 200

    @pytest.mark.django_db
    def test_bad_uploads_and_unfinished_downloads(self, setup, workspace):
        client = client_for(setup["member"])
        bad = client.post(
            attachments(workspace, setup), {"name": "x.exe", "type": "application/x-msdownload"}, format="json"
        )
        assert bad.status_code == 400
        pending = FileAsset.objects.create(
            attributes={"name": "p.pdf"},
            asset=f"{workspace.id}/p.pdf",
            workspace=workspace,
            project=setup["project"],
            issue=setup["issue"],
            entity_type="ISSUE_ATTACHMENT",
            is_uploaded=False,
        )
        assert client.get(attachments(workspace, setup, path=f"{pending.id}/")).status_code == 400

    @pytest.mark.django_db
    def test_a_work_item_from_another_project_is_refused(self, setup, workspace):
        other = Project.objects.create(name="Other", identifier="OTX", workspace=workspace)
        state = State.objects.create(name="T", project=other, workspace=workspace, group="unstarted")
        foreign = Issue.objects.create(name="Theirs", project=other, state=state)
        client = client_for(setup["member"])
        project_url = f"/api/assets/v2/workspaces/{workspace.slug}/projects/{setup['project'].id}"
        url = f"{project_url}/issues/{foreign.id}/attachments/"
        response = client.post(url, {"name": "x.pdf", "type": "application/pdf", "size": 10}, format="json")
        assert response.status_code == 404
        assert not FileAsset.objects.filter(issue=foreign).exists()

    @pytest.mark.django_db
    def test_people_outside_the_project_are_refused(self, setup, workspace):
        client = client_for(setup["outsider"])
        assert client.get(attachments(workspace, setup)).status_code == 403
        response = client.post(
            attachments(workspace, setup), {"name": "x.pdf", "type": "application/pdf"}, format="json"
        )
        assert response.status_code == 403


@pytest.mark.contract
class TestUploadSizes:
    """A size that isn't a number, or is negative, is refused instead of crashing the upload."""

    @pytest.mark.django_db
    @pytest.mark.parametrize("size", ["lots", -5])
    def test_bad_sizes_are_refused(self, session_client, workspace, setup, size):
        image = {"name": "a.png", "type": "image/png", "size": size}
        with mock.patch("plane.app.views.issue.attachment.issue_activity.delay"):
            responses = [
                session_client.post(
                    "/api/assets/v2/user-assets/", {**image, "entity_type": "USER_AVATAR"}, format="json"
                ),
                session_client.post(ws(workspace), {**image, "entity_type": "PROJECT_COVER"}, format="json"),
                session_client.post(
                    ws(workspace, f"projects/{setup['project'].id}/"),
                    {**image, "entity_type": "ISSUE_DESCRIPTION"},
                    format="json",
                ),
                client_for(setup["member"]).post(
                    attachments(workspace, setup),
                    {"name": "p.pdf", "type": "application/pdf", "size": size},
                    format="json",
                ),
            ]
        assert [r.status_code for r in responses] == [400, 400, 400, 400]

    @pytest.mark.django_db
    def test_an_empty_file_is_fine(self, session_client):
        empty = {"name": "a.png", "type": "image/png", "size": 0, "entity_type": "USER_AVATAR"}
        assert session_client.post("/api/assets/v2/user-assets/", empty, format="json").status_code == 200


def upload(client, url, entity_type, **extra):
    response = client.post(
        url, {"name": "a.png", "type": "image/png", "size": 10, "entity_type": entity_type, **extra}, format="json"
    )
    assert response.status_code == status.HTTP_200_OK, response.data
    return response.data["asset_id"]


def guest_of(workspace, project):
    guest = make_user("guest")
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
    return guest


@pytest.mark.contract
class TestWhoChangesWhichFile:
    """Workspace logo: workspace admins. Project cover: project admins. Guests: only files they uploaded."""

    @pytest.mark.django_db
    def test_workspace_logo(self, session_client, workspace, setup):
        first = upload(session_client, ws(workspace), "WORKSPACE_LOGO", entity_identifier=str(workspace.id))
        session_client.patch(ws(workspace, f"{first}/"), {}, format="json")
        member = client_for(setup["member"])
        assert member.patch(ws(workspace, f"{first}/"), {}, format="json").status_code == 403
        assert member.delete(ws(workspace, f"{first}/")).status_code == 403
        # a new logo replaces the old one
        second = upload(session_client, ws(workspace), "WORKSPACE_LOGO", entity_identifier=str(workspace.id))
        assert session_client.patch(ws(workspace, f"{second}/"), {}, format="json").status_code == 204
        assert FileAsset.all_objects.get(pk=first).is_deleted
        assert session_client.delete(ws(workspace, f"{second}/")).status_code == 204
        workspace.refresh_from_db()
        assert workspace.logo_asset_id is None

    @pytest.mark.django_db
    def test_project_cover(self, session_client, workspace, setup):
        project = setup["project"]
        first = upload(session_client, ws(workspace), "PROJECT_COVER", entity_identifier=str(project.id))
        assert session_client.patch(ws(workspace, f"{first}/"), {}, format="json").status_code == 204
        second = upload(session_client, ws(workspace), "PROJECT_COVER", entity_identifier=str(project.id))
        assert session_client.patch(ws(workspace, f"{second}/"), {}, format="json").status_code == 204
        project.refresh_from_db()
        assert str(project.cover_image_asset_id) == second and FileAsset.all_objects.get(pk=first).is_deleted
        member = client_for(setup["member"])
        assert member.delete(ws(workspace, f"{second}/")).status_code == 403
        theirs = upload(member, ws(workspace, f"projects/{project.id}/"), "PROJECT_COVER")
        bulk = member.post(
            ws(workspace, f"projects/{project.id}/{project.id}/bulk/"), {"asset_ids": [theirs]}, format="json"
        )
        assert bulk.status_code == 403
        project.refresh_from_db()
        assert str(project.cover_image_asset_id) == second
        assert session_client.delete(ws(workspace, f"{second}/")).status_code == 204
        project.refresh_from_db()
        assert project.cover_image_asset_id is None

    @pytest.mark.django_db
    def test_guests_change_only_their_own_files(self, session_client, workspace, setup):
        project = setup["project"]
        base = ws(workspace, f"projects/{project.id}/")
        guest = client_for(guest_of(workspace, project))
        colleagues = upload(client_for(setup["member"]), base, "ISSUE_DESCRIPTION")
        own = upload(guest, base, "ISSUE_DESCRIPTION")
        assert guest.delete(f"{base}{colleagues}/").status_code == 403
        assert guest.patch(f"{base}{colleagues}/", {"attributes": {"name": "x"}}, format="json").status_code == 403
        assert guest.delete(ws(workspace, f"{colleagues}/")).status_code == 403
        assert not FileAsset.objects.get(pk=colleagues).is_deleted
        assert guest.delete(f"{base}{own}/").status_code == 204
        # members still edit each other's descriptions
        assert session_client.delete(f"{base}{colleagues}/").status_code == 204


@pytest.mark.contract
class TestLinkingFiles:
    @pytest.mark.django_db
    def test_pages_comments_and_drafts(self, session_client, workspace, setup, create_user):
        from plane.db.models import DraftIssue, IssueComment, Page, ProjectPage

        project = setup["project"]
        base = ws(workspace, f"projects/{project.id}/")
        page = Page.objects.create(name="Spec", workspace=workspace, owned_by=create_user)
        ProjectPage.objects.create(page=page, project=project, workspace=workspace)
        comment = IssueComment.objects.create(
            issue=setup["issue"], project=project, workspace=workspace, comment_html="<p>x</p>", actor=create_user
        )
        draft = DraftIssue.objects.create(name="Idea", workspace=workspace, project=project)
        DraftIssue.objects.filter(pk=draft.pk).update(created_by=create_user)
        for entity_type, entity, field in (
            ("PAGE_DESCRIPTION", page, "page_id"),
            ("COMMENT_DESCRIPTION", comment, "comment_id"),
            ("DRAFT_ISSUE_DESCRIPTION", draft, "draft_issue_id"),
        ):
            asset_id = upload(session_client, base, entity_type, entity_identifier=str(entity.id))
            assert (
                session_client.post(f"{base}{entity.id}/bulk/", {"asset_ids": [asset_id]}, format="json").status_code
                == 204
            )
            assert getattr(FileAsset.objects.get(pk=asset_id), field) == entity.id
        # workspace uploads take the same kinds of files
        for entity_type, entity in (("PAGE_DESCRIPTION", page), ("COMMENT_DESCRIPTION", comment)):
            asset_id = upload(session_client, ws(workspace), entity_type, entity_identifier=str(entity.id))
            assert FileAsset.objects.filter(pk=asset_id).exists()

    @pytest.mark.django_db
    def test_nothing_is_linked_to_another_project_or_someone_elses_draft(self, session_client, workspace, setup):
        from plane.db.models import DraftIssue, IssueComment, Page, ProjectPage

        project, other = setup["project"], Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        state = State.objects.create(name="T", project=other, workspace=workspace, group="started")
        foreign_issue = Issue.objects.create(name="Theirs", project=other, state=state)
        foreign_page = Page.objects.create(name="Theirs", workspace=workspace, owned_by=setup["member"])
        ProjectPage.objects.create(page=foreign_page, project=other, workspace=workspace)
        foreign_comment = IssueComment.objects.create(
            issue=foreign_issue, project=other, workspace=workspace, comment_html="<p>x</p>", actor=setup["member"]
        )
        their_draft = DraftIssue.objects.create(name="Theirs", workspace=workspace, project=project)
        DraftIssue.objects.filter(pk=their_draft.pk).update(created_by=setup["member"])
        base = ws(workspace, f"projects/{project.id}/")
        for entity_type, entity in (
            ("ISSUE_DESCRIPTION", foreign_issue),
            ("PAGE_DESCRIPTION", foreign_page),
            ("COMMENT_DESCRIPTION", foreign_comment),
            ("DRAFT_ISSUE_DESCRIPTION", their_draft),
        ):
            asset_id = upload(session_client, base, entity_type)
            refused = session_client.post(f"{base}{entity.id}/bulk/", {"asset_ids": [asset_id]}, format="json")
            assert refused.status_code == 404, entity_type

    @pytest.mark.django_db
    def test_downloading_a_missing_file(self, session_client, workspace, setup):
        missing = uuid4()
        assert session_client.get(ws(workspace, f"download/{missing}/")).status_code == 404
        assert (
            session_client.get(ws(workspace, f"projects/{setup['project'].id}/download/{missing}/")).status_code == 404
        )
        assert (
            session_client.post(
                ws(workspace, f"projects/{setup['project'].id}/{setup['issue'].id}/bulk/"),
                {"asset_ids": [str(missing)]},
                format="json",
            ).status_code
            == 404
        )
        bad = session_client.post(
            f"/api/assets/v2/workspaces/{workspace.slug}/projects/{setup['project'].id}/",
            {"name": "a.png", "type": "image/png", "entity_type": "NOPE"},
            format="json",
        )
        assert bad.status_code == 400
        bad_type = session_client.post(
            f"/api/assets/v2/workspaces/{workspace.slug}/projects/{setup['project'].id}/",
            {"name": "a.exe", "type": "application/x-msdownload", "entity_type": "ISSUE_DESCRIPTION"},
            format="json",
        )
        assert bad_type.status_code == 400


@pytest.mark.contract
class TestOldAttachmentUploads:
    """The old direct-upload route follows the same file rules as the current one."""

    @pytest.fixture(autouse=True)
    def memory_storage(self, settings):
        settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}}
        with mock.patch("plane.app.views.issue.attachment.issue_activity.delay"):
            yield

    def upload(
        self,
        client,
        workspace,
        setup,
        name="plan.pdf",
        content=b"%PDF-1.4 plan",
        content_type="application/pdf",
        **extra,
    ):
        from django.core.files.uploadedfile import SimpleUploadedFile

        file = SimpleUploadedFile(name, content, content_type=content_type)
        return client.post(attachments(workspace, setup, version="v1"), {"asset": file, **extra}, format="multipart")

    @pytest.mark.django_db
    def test_upload_and_remove(self, setup, workspace, create_user):
        client = client_for(setup["member"])
        created = self.upload(client, workspace, setup)
        assert created.status_code == 201, created.data
        asset = FileAsset.objects.get(pk=created.data["id"])
        assert asset.issue_id == setup["issue"].id and asset.entity_type == "ISSUE_ATTACHMENT"
        assert asset.is_uploaded and asset.attributes == {"name": "plan.pdf", "type": "application/pdf", "size": 13}
        missing = attachments(workspace, setup, version="v1", path=f"{uuid4()}/")
        assert client_for(create_user).delete(missing).status_code == 404
        assert client.delete(attachments(workspace, setup, version="v1", path=f"{asset.id}/")).status_code == 204
        assert not FileAsset.objects.filter(pk=asset.pk).exists()

    @pytest.mark.django_db
    def test_bad_files_are_refused(self, setup, workspace, settings):
        client = client_for(setup["member"])
        assert (
            self.upload(client, workspace, setup, name="run.exe", content_type="application/x-msdownload").status_code
            == 400
        )
        settings.FILE_SIZE_LIMIT = 4
        assert self.upload(client, workspace, setup).status_code == 400
        assert client.post(attachments(workspace, setup, version="v1"), {}, format="multipart").status_code == 400
        assert not FileAsset.objects.filter(issue=setup["issue"]).exclude(pk=setup["attachment"].pk).exists()

    @pytest.mark.django_db
    def test_an_upload_cannot_be_tied_to_other_things(self, setup, workspace, create_user):
        client = client_for(setup["member"])
        created = self.upload(
            client, workspace, setup, user=str(create_user.id), entity_type="USER_AVATAR", is_deleted="true"
        )
        assert created.status_code == 201, created.data
        asset = FileAsset.objects.get(pk=created.data["id"])
        assert asset.user_id is None and asset.entity_type == "ISSUE_ATTACHMENT" and not asset.is_deleted

    @pytest.mark.django_db
    def test_a_work_item_from_another_project_is_refused(self, setup, workspace):
        other = Project.objects.create(name="Other", identifier="OTY", workspace=workspace)
        state = State.objects.create(name="T", project=other, workspace=workspace, group="unstarted")
        foreign = Issue.objects.create(name="Theirs", project=other, state=state)
        response = self.upload(client_for(setup["member"]), workspace, {"project": setup["project"], "issue": foreign})
        assert response.status_code == 404


@pytest.mark.contract
class TestOldDirectUploads:
    """The old workspace and personal upload routes take only a checked file; nothing else from the request."""

    @pytest.fixture(autouse=True)
    def memory_storage(self, settings):
        settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}}

    def file(self, name="logo.png", content=b"\x89PNG\r\n\x1a\nimage", content_type="image/png"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile(name, content, content_type=content_type)

    @pytest.mark.django_db
    def test_workspace_upload_cant_be_tied_to_a_work_item(self, setup, workspace):
        from plane.db.models import Workspace

        elsewhere = Workspace.objects.create(name="Else", slug=f"else-{uuid4().hex[:6]}", owner=setup["member"])
        theirs = Project.objects.create(name="Theirs", identifier="THF", workspace=elsewhere)
        client = client_for(setup["member"])
        url = f"/api/workspaces/{workspace.slug}/file-assets/"
        created = client.post(
            url,
            {"asset": self.file(), "project": str(theirs.id), "issue": str(setup["issue"].id), "is_uploaded": "false"},
            format="multipart",
        )
        assert created.status_code == 201, created.data
        asset = FileAsset.objects.get(pk=created.data["id"])
        assert asset.workspace_id == workspace.id and asset.project_id is None and asset.issue_id is None
        assert asset.is_uploaded and asset.attributes["type"] == "image/png"
        exe = client.post(url, {"asset": self.file("x.exe", b"MZ....", "application/x-msdownload")}, format="multipart")
        assert exe.status_code == 400
        assert client.post(url, {}, format="multipart").status_code == 400

    @pytest.mark.django_db
    def test_personal_uploads(self, setup, settings, create_user):
        client = client_for(setup["member"])
        created = client.post(
            "/api/users/file-assets/", {"asset": self.file(), "user": str(create_user.id)}, format="multipart"
        )
        assert created.status_code == 201, created.data
        asset = FileAsset.objects.get(pk=created.data["id"])
        assert asset.user_id is None and asset.workspace_id is None
        key = asset.asset.name
        found = client.get(f"/api/users/file-assets/{key}/")
        assert found.status_code == 200 and found.data["status"] is True
        # someone else's key shows nothing and can't be removed
        other = client_for(create_user)
        assert other.get(f"/api/users/file-assets/{key}/").data["status"] is False
        assert other.delete(f"/api/users/file-assets/{key}/").status_code == 404
        assert client.delete(f"/api/users/file-assets/{key}/").status_code == 204
        assert FileAsset.objects.get(pk=asset.pk).is_deleted
        settings.FILE_SIZE_LIMIT = 3
        assert client.post("/api/users/file-assets/", {"asset": self.file()}, format="multipart").status_code == 400
