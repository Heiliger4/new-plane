"""An unexpected error answers with a generic message: no exception text, stack trace or internal details."""

# Python imports
from unittest import mock

# Third party imports
import pytest

SECRET_DETAIL = "connection to db-internal.example:5432 failed for user plane_admin"


def assert_generic(response):
    assert response.status_code == 500
    body = response.content.decode()
    assert SECRET_DETAIL not in body and "Traceback" not in body and "RuntimeError" not in body
    assert response.json() == {"error": "Something went wrong please try again later"}


@pytest.fixture(autouse=True)
def production_mode(settings):
    settings.DEBUG = False


@pytest.mark.contract
class TestUnexpectedErrors:
    @pytest.mark.django_db
    def test_app_api(self, session_client):
        with mock.patch("plane.app.views.user.base.UserEndpoint.retrieve", side_effect=RuntimeError(SECRET_DETAIL)):
            assert_generic(session_client.get("/api/users/me/"))

    @pytest.mark.django_db
    def test_public_api_with_an_api_key(self, api_key_client, workspace):
        with mock.patch(
            "plane.api.views.project.ProjectListCreateAPIEndpoint.get", side_effect=RuntimeError(SECRET_DETAIL)
        ):
            assert_generic(api_key_client.get(f"/api/v1/workspaces/{workspace.slug}/projects/"))
