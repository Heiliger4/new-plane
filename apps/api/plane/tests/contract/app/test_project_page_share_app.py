"""Contract tests for project page sharing: private, specific people, project and public link."""

import uuid
from unittest import mock

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    FileAsset,
    Page,
    PageShareMember,
    Project,
    ProjectMember,
    ProjectPage,
    User,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.app.views.page.base.page_transaction.delay"),
        mock.patch("plane.app.views.page.base.recent_visited_task.delay"),
    ):
        yield


def make_member(workspace, project, prefix, role=15):
    user = User.objects.create(email=f"{prefix}-{uuid.uuid4().hex[:6]}@eaglelionsystems.com", username=uuid.uuid4().hex)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(workspace=workspace, project=project, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(workspace, create_user):
    project = Project.objects.create(name="Docs", identifier="DOCS", workspace=workspace)
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=15)
    page = Page.objects.create(workspace=workspace, owned_by=create_user, access=Page.PRIVATE_ACCESS, name="Plan")
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return {
        "owner": create_user,
        "project": project,
        "page": page,
        "teammate": make_member(workspace, project, "teammate"),
        "outsider": make_member(workspace, project, "outsider"),
        "guest": make_member(workspace, project, "guest", role=5),
    }


def share_url(workspace, project, page):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/share/"


def page_url(workspace, project, page):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/"


@pytest.mark.contract
class TestProjectPageSharing:
    def test_private_page_is_owner_only(self, workspace, setup):
        response = client_for(setup["teammate"]).get(page_url(workspace, setup["project"], setup["page"]))
        assert response.status_code == status.HTTP_403_FORBIDDEN

        response = client_for(setup["owner"]).get(share_url(workspace, setup["project"], setup["page"]))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["access_level"] == "private"

    def test_specific_people_can_open_and_edit_but_others_cannot(self, workspace, setup):
        url = share_url(workspace, setup["project"], setup["page"])
        response = client_for(setup["owner"]).patch(
            url, {"access_level": "specific_users", "shared_user_ids": [str(setup["teammate"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["access_level"] == "specific_users"
        setup["page"].refresh_from_db()
        assert setup["page"].access == Page.PRIVATE_ACCESS

        detail = page_url(workspace, setup["project"], setup["page"])
        teammate = client_for(setup["teammate"])
        assert teammate.get(detail).status_code == status.HTTP_200_OK
        assert teammate.patch(detail, {"name": "Plan v2"}, format="json").status_code == status.HTTP_200_OK
        listed = teammate.get(f"/api/workspaces/{workspace.slug}/projects/{setup['project'].id}/pages/")
        assert str(setup["page"].id) in {str(page["id"]) for page in listed.data}

        assert client_for(setup["outsider"]).get(detail).status_code == status.HTTP_403_FORBIDDEN

    def test_a_guest_it_is_shared_with_edits_it_only_with_edit_access(self, workspace, setup):
        project, page, guest = setup["project"], setup["page"], setup["guest"]
        owner = client_for(setup["owner"])
        response = owner.patch(
            share_url(workspace, project, page),
            {"access_level": "specific_users", "shared_user_ids": [str(guest.id)], "can_edit": False},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        reader = client_for(guest)
        listed = reader.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/").data
        assert str(page.id) in [str(row["id"]) for row in listed]
        opened = reader.get(page_url(workspace, project, page))
        assert opened.status_code == status.HTTP_200_OK and opened.data["can_edit"] is False
        # view only
        assert reader.patch(page_url(workspace, project, page), {"name": "Changed"}, format="json").status_code in (
            status.HTTP_403_FORBIDDEN,
            status.HTTP_400_BAD_REQUEST,
        )
        # invited by name with edit access: a guest edits it
        response = owner.patch(
            share_url(workspace, project, page),
            {"access_level": "specific_users", "shared_user_ids": [str(guest.id)], "can_edit": True},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert reader.get(page_url(workspace, project, page)).data["can_edit"] is True
        response = reader.patch(page_url(workspace, project, page), {"name": "Changed"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        description = page_url(workspace, project, page) + "description/"
        response = reader.patch(description, {"description_html": "<p>Notes</p>"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        versions = page_url(workspace, project, page) + "versions/"
        response = reader.post(versions, {"description_html": "<p>Notes</p>"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data

    def test_a_guest_reads_project_pages(self, workspace, setup):
        project, page, guest = setup["project"], setup["page"], setup["guest"]
        reader = client_for(guest)
        listed = reader.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/").data
        assert str(page.id) not in [str(row["id"]) for row in listed]
        owner = client_for(setup["owner"])
        response = owner.patch(
            share_url(workspace, project, page), {"access_level": "project", "can_edit": True}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        listed = reader.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/").data
        assert str(page.id) in [str(row["id"]) for row in listed]
        assert reader.get(page_url(workspace, project, page)).status_code == status.HTTP_200_OK
        # read-only, even when the people it's shared with may edit
        assert reader.patch(page_url(workspace, project, page), {"name": "Changed"}, format="json").status_code in (
            status.HTTP_403_FORBIDDEN,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_only_owner_changes_sharing_of_a_private_page(self, workspace, setup):
        response = client_for(setup["teammate"]).patch(
            share_url(workspace, setup["project"], setup["page"]), {"access_level": "project"}, format="json"
        )
        # the page is invisible to the teammate, so it is reported as missing
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_public_link_is_stable_readable_and_revocable(self, workspace, setup, api_client):
        url = share_url(workspace, setup["project"], setup["page"])
        owner = client_for(setup["owner"])
        token = owner.patch(url, {"access_level": "public"}, format="json").data["secret_token"]
        assert token
        assert owner.patch(url, {"access_level": "public"}, format="json").data["secret_token"] == token

        # the link only opens for someone logged in who is invited to the project
        assert api_client.get(f"/api/public/pages/{token}/").status_code == status.HTTP_401_UNAUTHORIZED
        stranger = User.objects.create(email=f"s-{uuid.uuid4().hex[:6]}@other.com", username=uuid.uuid4().hex)
        refused = client_for(stranger).get(f"/api/public/pages/{token}/")
        assert refused.status_code == status.HTTP_403_FORBIDDEN
        api_client = client_for(setup["outsider"])

        public = api_client.get(f"/api/public/pages/{token}/")
        assert public.status_code == status.HTTP_200_OK
        assert public.data["name"] == "Plan"
        assert public.data["project_name"] == "Docs"

        # every project member sees a public-link page, like a project page
        detail = page_url(workspace, setup["project"], setup["page"])
        assert client_for(setup["outsider"]).get(detail).status_code == status.HTTP_200_OK

        response = owner.patch(url, {"access_level": "project"}, format="json")
        assert response.data["secret_token"] is None
        assert api_client.get(f"/api/public/pages/{token}/").status_code == status.HTTP_404_NOT_FOUND

    def test_a_public_link_shows_the_pages_own_images_and_nothing_else(self, workspace, setup, api_client):
        def image(name):
            return FileAsset.objects.create(
                attributes={"name": name, "type": "image/png"},
                asset=f"x/{name}",
                workspace=workspace,
                project=setup["project"],
                is_uploaded=True,
                entity_type=FileAsset.EntityTypeContext.PAGE_DESCRIPTION,
            )

        shown, other = image("shown.png"), image("other.png")
        page = setup["page"]
        page.description_html = f'<p>Plan</p><image-component src="{shown.id}"></image-component>'
        page.save()
        owner = client_for(setup["owner"])
        token = owner.patch(
            share_url(workspace, setup["project"], page), {"access_level": "public"}, format="json"
        ).data["secret_token"]
        assert api_client.get(f"/api/public/pages/{token}/assets/{shown.id}/").status_code == 401
        api_client = client_for(setup["outsider"])

        with mock.patch(
            "plane.utils.public_page_assets.S3Storage.generate_presigned_url", return_value="https://files.test/shown"
        ):
            response = api_client.get(f"/api/public/pages/{token}/assets/{shown.id}/")
            assert response.status_code == status.HTTP_302_FOUND
            assert response["Location"] == "https://files.test/shown"
            # an image that isn't in this page, even in the same project, stays private
            assert api_client.get(f"/api/public/pages/{token}/assets/{other.id}/").status_code == 404
            # and a bad or turned-off link shows nothing
            assert api_client.get(f"/api/public/pages/nope/assets/{shown.id}/").status_code == 404
            owner.patch(share_url(workspace, setup["project"], page), {"access_level": "project"}, format="json")
            assert api_client.get(f"/api/public/pages/{token}/assets/{shown.id}/").status_code == 404

    def test_legacy_access_toggle_clears_invitees_and_link(self, workspace, setup):
        url = share_url(workspace, setup["project"], setup["page"])
        owner = client_for(setup["owner"])
        owner.patch(
            url, {"access_level": "specific_users", "shared_user_ids": [str(setup["teammate"].id)]}, format="json"
        )

        access_url = f"/api/workspaces/{workspace.slug}/projects/{setup['project'].id}/pages/{setup['page'].id}/access/"
        owner.post(access_url, {"access": Page.PUBLIC_ACCESS}, format="json")
        owner.post(access_url, {"access": Page.PRIVATE_ACCESS}, format="json")

        assert not PageShareMember.objects.filter(page=setup["page"]).exists()
        detail = page_url(workspace, setup["project"], setup["page"])
        assert client_for(setup["teammate"]).get(detail).status_code == status.HTTP_403_FORBIDDEN

    def test_view_only_sharing_lets_people_read_but_not_edit(self, workspace, setup):
        owner = client_for(setup["owner"])
        response = owner.patch(
            share_url(workspace, setup["project"], setup["page"]),
            {"access_level": "specific_users", "shared_user_ids": [str(setup["teammate"].id)], "can_edit": False},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["can_edit"] is False

        detail = page_url(workspace, setup["project"], setup["page"])
        teammate = client_for(setup["teammate"])
        opened = teammate.get(detail)
        assert opened.status_code == status.HTTP_200_OK
        assert opened.data["can_edit"] is False
        # neither the page itself nor its content can be changed
        assert teammate.patch(detail, {"name": "Changed"}, format="json").status_code == status.HTTP_403_FORBIDDEN
        content = teammate.patch(f"{detail}description/", {"description_html": "<p>x</p>"}, format="json")
        assert content.status_code == status.HTTP_403_FORBIDDEN
        # the owner still can
        assert owner.get(detail).data["can_edit"] is True
        assert owner.patch(detail, {"name": "Plan v3"}, format="json").status_code == status.HTTP_200_OK

    def test_project_wide_view_only(self, workspace, setup):
        client_for(setup["owner"]).patch(
            share_url(workspace, setup["project"], setup["page"]),
            {"access_level": "project", "can_edit": False},
            format="json",
        )
        detail = page_url(workspace, setup["project"], setup["page"])
        outsider = client_for(setup["outsider"])
        assert outsider.get(detail).status_code == status.HTTP_200_OK
        assert outsider.patch(detail, {"name": "Changed"}, format="json").status_code == status.HTTP_403_FORBIDDEN
        # switching back to edit restores it
        client_for(setup["owner"]).patch(
            share_url(workspace, setup["project"], setup["page"]),
            {"access_level": "project", "can_edit": True},
            format="json",
        )
        assert outsider.patch(detail, {"name": "Changed"}, format="json").status_code == status.HTTP_200_OK
