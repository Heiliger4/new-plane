"""A page's header and footer (view_props.header_footer): kept on the page for everyone, checked on the way in."""

import pytest
from rest_framework import status

from plane.db.models import Page, Project, ProjectMember, ProjectPage

PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)

HEADER_FOOTER = {
    "left_image": PNG,
    "left_text": "",
    "right_image": None,
    "right_text": "CBE Super App",
    "left_image_size": 40,
    "divider": True,
    "footer_text": "CBE Super App User Guide",
    "page_numbers": True,
    "cover_pages": 1,
    "hide_on_cover": True,
}


@pytest.fixture
def page_url(db, workspace, create_user):
    project = Project.objects.create(name="Alpha", identifier="ALP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    page = Page.objects.create(workspace=workspace, name="Guide", owned_by=create_user, access=Page.PUBLIC_ACCESS)
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page, f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/"


@pytest.mark.contract
class TestPageHeaderFooter:
    @pytest.mark.django_db
    def test_saved_on_the_page_with_its_other_view_settings(self, session_client, page_url):
        page, url = page_url
        view_props = {"full_width": True, "header_footer": HEADER_FOOTER}
        response = session_client.patch(url, {"view_props": view_props}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        page.refresh_from_db()
        assert page.view_props == view_props
        assert session_client.get(url).data["view_props"]["header_footer"]["footer_text"] == "CBE Super App User Guide"

    @pytest.mark.django_db
    def test_taken_away(self, session_client, page_url):
        page, url = page_url
        session_client.patch(url, {"view_props": {"header_footer": HEADER_FOOTER}}, format="json")
        response = session_client.patch(url, {"view_props": {"header_footer": None}}, format="json")
        assert response.status_code == status.HTTP_200_OK
        page.refresh_from_db()
        assert page.view_props["header_footer"] is None

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "change",
        [
            {"left_image": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="},
            {"right_image": "https://example.com/logo.png"},
            {"left_image": "data:image/png;base64," + "A" * 400_000},
            {"footer_text": "x" * 201},
            {"cover_pages": 50},
            {"cover_pages": "2"},
            {"page_numbers": "yes"},
            {"left_image_size": 200},
            {"right_image_size": 4},
            {"left_image_size": "40"},
        ],
    )
    def test_refused(self, session_client, page_url, change):
        page, url = page_url
        response = session_client.patch(
            url, {"view_props": {"header_footer": {**HEADER_FOOTER, **change}}}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        page.refresh_from_db()
        assert not (page.view_props or {}).get("header_footer")
