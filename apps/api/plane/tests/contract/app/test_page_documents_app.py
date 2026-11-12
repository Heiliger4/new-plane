"""
Documents attached to project pages (the page's Documents tab) and the two role permissions behind them:
"Upload documents to pages" and "Remove documents from pages".
"""

from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import FileAsset, Page, Project, ProjectMember, ProjectPage, User, WorkspaceMember
from plane.utils.permissions.access import ensure_roles
from plane.utils.permissions.registry import PAGES_REMOVE_DOCUMENTS, PAGES_UPLOAD_DOCUMENTS

PDF = {"name": "Q3 report.pdf", "type": "application/pdf", "size": 1024}


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", display_name=f"{prefix}{uid[:3]}"
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def role_id(workspace, key):
    return str(next(role.id for role in ensure_roles(workspace.id) if role.key == key))


def give_role(session_client, workspace, user, permissions):
    """A member-level custom role holding `permissions`, assigned to `user`."""
    response = session_client.post(
        f"/api/workspaces/{workspace.slug}/roles/",
        {"name": f"Writers {uuid4().hex[:4]}", "base_role": 15, "permissions": permissions},
        format="json",
    )
    assert response.status_code == status.HTTP_201_CREATED, response.data
    response = session_client.put(
        f"/api/workspaces/{workspace.slug}/roles/members/{user.id}/", {"role_id": response.data["id"]}, format="json"
    )
    assert response.status_code == status.HTTP_200_OK, response.data


@pytest.fixture(autouse=True)
def fake_storage():
    with (
        mock.patch(
            "plane.app.views.page.document.S3Storage.generate_presigned_post",
            return_value={"url": "http://storage/upload", "fields": {"key": "x"}},
        ),
        mock.patch(
            "plane.app.views.page.document.S3Storage.generate_presigned_url",
            return_value="http://storage/download?sig=1",
        ),
        mock.patch("plane.app.views.page.document.get_asset_object_metadata.delay"),
    ):
        yield


@pytest.fixture
def setup(db, workspace, create_user):
    """Project Alpha with a project-wide page; Mia (member) and Gus (guest) work in Alpha."""
    alpha = Project.objects.create(name="Alpha", identifier="ALP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=alpha, member=create_user, role=20)
    page = Page.objects.create(workspace=workspace, name="Handbook", owned_by=create_user, access=Page.PUBLIC_ACCESS)
    ProjectPage.objects.create(workspace=workspace, project=alpha, page=page)
    mia, gus = make_user("mia"), make_user("gus")
    WorkspaceMember.objects.create(workspace=workspace, member=mia, role=15)
    WorkspaceMember.objects.create(workspace=workspace, member=gus, role=5)
    ProjectMember.objects.create(project=alpha, member=mia, role=15)
    ProjectMember.objects.create(project=alpha, member=gus, role=5)
    return {
        "page": page,
        "mia": mia,
        "gus": gus,
        "url": f"/api/workspaces/{workspace.slug}/projects/{alpha.id}/pages/{page.id}/documents/",
    }


def upload(client, url, data=PDF):
    """Start an upload and finish it, as the browser does; returns the start response and the document id."""
    started = client.post(url, data, format="json")
    if started.status_code != status.HTTP_200_OK:
        return started, None
    finished = client.patch(f"{url}{started.data['asset_id']}/")
    assert finished.status_code == status.HTTP_200_OK, finished.data
    return started, started.data["asset_id"]


@pytest.mark.contract
class TestPageDocumentPermissions:
    @pytest.mark.django_db
    def test_admin_level_roles_hold_both_permissions_member_and_guest_do_not(self, session_client, workspace):
        data = session_client.get(f"/api/workspaces/{workspace.slug}/roles/").data
        roles = {role["key"]: role for role in data["roles"]}
        for key in ("admin", "ceo", "director"):
            assert {PAGES_UPLOAD_DOCUMENTS, PAGES_REMOVE_DOCUMENTS} <= set(roles[key]["permissions"])
        for key in ("member", "guest"):
            assert PAGES_UPLOAD_DOCUMENTS not in roles[key]["permissions"]
            assert PAGES_REMOVE_DOCUMENTS not in roles[key]["permissions"]
        groups = {item["key"]: item["group"] for item in data["permissions"]}
        assert groups[PAGES_UPLOAD_DOCUMENTS] == groups[PAGES_REMOVE_DOCUMENTS] == "Pages"
        # guests can't be given them
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/roles/",
            {"name": "Visitor", "base_role": 5, "permissions": [PAGES_UPLOAD_DOCUMENTS]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestPageDocuments:
    @pytest.mark.django_db
    def test_an_admin_uploads_and_everyone_on_the_page_downloads(self, session_client, setup):
        started, document_id = upload(session_client, setup["url"])
        assert started.data["upload_data"]["url"] == "http://storage/upload"
        document = FileAsset.objects.get(pk=document_id)
        assert document.entity_type == FileAsset.EntityTypeContext.PAGE_ATTACHMENT
        assert document.page_id == setup["page"].id and document.is_uploaded
        assert document.asset_url.endswith(f"/pages/{setup['page'].id}/documents/{document_id}/")

        for user in (setup["mia"], setup["gus"]):
            listed = client_for(user).get(setup["url"])
            assert listed.status_code == status.HTTP_200_OK
            assert [row["id"] for row in listed.data] == [document_id]
            assert listed.data[0]["attributes"]["name"] == "Q3 report.pdf"
            download = client_for(user).get(f"{setup['url']}{document_id}/")
            assert download.status_code == status.HTTP_302_FOUND
            assert download["Location"] == "http://storage/download?sig=1"

    @pytest.mark.django_db
    def test_unfinished_uploads_are_not_listed(self, session_client, setup):
        started = session_client.post(setup["url"], PDF, format="json")
        assert started.status_code == status.HTTP_200_OK
        assert session_client.get(setup["url"]).data == []
        assert session_client.get(f"{setup['url']}{started.data['asset_id']}/").status_code == 404

    @pytest.mark.django_db
    def test_a_member_needs_the_upload_permission(self, session_client, workspace, setup):
        mia = client_for(setup["mia"])
        refused = mia.post(setup["url"], PDF, format="json")
        assert refused.status_code == status.HTTP_403_FORBIDDEN
        assert "Upload documents to pages" in refused.data["error"]

        give_role(session_client, workspace, setup["mia"], [PAGES_UPLOAD_DOCUMENTS])
        started, document_id = upload(mia, setup["url"])
        assert started.status_code == status.HTTP_200_OK and document_id

    @pytest.mark.django_db
    def test_uploaders_remove_their_own_documents_the_remove_permission_removes_anyones(
        self, session_client, workspace, setup
    ):
        _, admins_document = upload(session_client, setup["url"])
        give_role(session_client, workspace, setup["mia"], [PAGES_UPLOAD_DOCUMENTS])
        mia = client_for(setup["mia"])
        _, mias_document = upload(mia, setup["url"])

        # someone else's: refused without "Remove documents from pages"
        refused = mia.delete(f"{setup['url']}{admins_document}/")
        assert refused.status_code == status.HTTP_403_FORBIDDEN
        assert "Remove documents from pages" in refused.data["error"]
        # her own: fine
        assert mia.delete(f"{setup['url']}{mias_document}/").status_code == status.HTTP_204_NO_CONTENT

        give_role(session_client, workspace, setup["mia"], [PAGES_REMOVE_DOCUMENTS])
        assert mia.delete(f"{setup['url']}{admins_document}/").status_code == status.HTTP_204_NO_CONTENT
        assert session_client.get(setup["url"]).data == []
        # removed documents are soft deleted, so the files are cleaned up with other deleted assets
        assert FileAsset.all_objects.filter(pk=admins_document, is_deleted=True, deleted_at__isnull=False).exists()

    @pytest.mark.django_db
    def test_guests_only_download(self, session_client, setup):
        _, document_id = upload(session_client, setup["url"])
        gus = client_for(setup["gus"])
        assert gus.post(setup["url"], PDF, format="json").status_code == status.HTTP_403_FORBIDDEN
        assert gus.delete(f"{setup['url']}{document_id}/").status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_the_permission_is_not_enough_without_the_right_to_edit_the_page(self, session_client, workspace, setup):
        give_role(session_client, workspace, setup["mia"], [PAGES_UPLOAD_DOCUMENTS, PAGES_REMOVE_DOCUMENTS])
        mia = client_for(setup["mia"])
        page = setup["page"]

        page.shared_can_edit = False
        page.save(update_fields=["shared_can_edit"])
        assert mia.post(setup["url"], PDF, format="json").status_code == status.HTTP_403_FORBIDDEN
        page.shared_can_edit = True
        page.is_locked = True
        page.save(update_fields=["shared_can_edit", "is_locked"])
        assert mia.post(setup["url"], PDF, format="json").status_code == status.HTTP_403_FORBIDDEN
        page.is_locked = False
        page.archived_at = timezone.now()
        page.save(update_fields=["is_locked", "archived_at"])
        assert mia.post(setup["url"], PDF, format="json").status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_a_private_page_and_other_projects_stay_closed(self, session_client, workspace, setup, create_user):
        _, document_id = upload(session_client, setup["url"])
        page = setup["page"]
        page.access = Page.PRIVATE_ACCESS
        page.save(update_fields=["access"])
        mia = client_for(setup["mia"])
        assert mia.get(setup["url"]).status_code == status.HTTP_404_NOT_FOUND
        assert mia.get(f"{setup['url']}{document_id}/").status_code == status.HTTP_404_NOT_FOUND

        # someone outside the project can't reach the page's documents at all
        outsider = make_user("out")
        WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15)
        page.access = Page.PUBLIC_ACCESS
        page.save(update_fields=["access"])
        assert client_for(outsider).get(setup["url"]).status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_only_files_the_app_accepts_and_within_the_size_limit(self, session_client, setup, settings):
        bad_type = session_client.post(setup["url"], {**PDF, "type": "application/x-msdownload"}, format="json")
        assert bad_type.status_code == status.HTTP_400_BAD_REQUEST
        too_big = session_client.post(setup["url"], {**PDF, "size": settings.FILE_SIZE_LIMIT + 1}, format="json")
        assert too_big.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_only_the_uploader_finishes_an_upload(self, session_client, workspace, setup):
        started = session_client.post(setup["url"], PDF, format="json")
        mia = client_for(setup["mia"])
        assert mia.patch(f"{setup['url']}{started.data['asset_id']}/").status_code == status.HTTP_403_FORBIDDEN
        assert not FileAsset.objects.get(pk=started.data["asset_id"]).is_uploaded
