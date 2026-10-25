"""
Exports are private: stored without a public link, listed and downloaded only by their creator or a workspace admin,
through short-lived links made on request.
"""

# Python imports
import io
import uuid
from unittest import mock

# Third party imports
import pytest
from rest_framework.test import APIClient

# Module imports
from plane.db.models import ExporterHistory, User, WorkspaceMember


def make_user(prefix):
    uid = uuid.uuid4().hex[:8]
    return User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def people(db, workspace, create_user):
    hana, dawit = make_user("hana"), make_user("dawit")
    for user in (hana, dawit):
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return {"admin": create_user, "hana": hana, "dawit": dawit}


def export_by(workspace, user, status="completed"):
    return ExporterHistory.objects.create(
        workspace=workspace,
        initiated_by=user,
        provider="xlsx",
        type="issue_exports",
        status=status,
        key=f"{workspace.id}/export-test-{uuid.uuid4().hex[:6]}.zip",
        project=[],
    )


@pytest.mark.contract
class TestExports:
    @pytest.mark.django_db
    def test_members_list_only_their_own_exports_and_admins_all(self, workspace, people):
        mine, theirs = export_by(workspace, people["hana"]), export_by(workspace, people["dawit"])
        url = f"/api/workspaces/{workspace.slug}/export-issues/?per_page=50&cursor=50:0:0"

        def ids(user):
            return {row["id"] for row in client_for(user).get(url).json()["results"]}

        assert ids(people["hana"]) == {str(mine.id)}
        assert ids(people["admin"]) >= {str(mine.id), str(theirs.id)}
        row = client_for(people["hana"]).get(url).json()["results"][0]
        assert row["can_download"] is True and "url" not in row

    @pytest.mark.django_db
    def test_downloads_are_short_lived_links_for_the_creator_or_an_admin(self, workspace, people):
        export = export_by(workspace, people["hana"])
        url = f"/api/workspaces/{workspace.slug}/export-issues/{export.id}/download/"
        with mock.patch(
            "plane.app.views.exporter.base.S3Storage.generate_presigned_url", return_value="http://storage/x?sig=1"
        ) as presign:
            mine = client_for(people["hana"]).get(url)
            admin = client_for(people["admin"]).get(url)
            other = client_for(people["dawit"]).get(url)
        assert mine.status_code == 200 and mine.json()["url"] == "http://storage/x?sig=1"
        assert admin.status_code == 200
        assert other.status_code == 404  # another member can't, and isn't told it exists
        kwargs = presign.call_args.kwargs
        assert kwargs["expiration"] == 300 and kwargs["disposition"] == "attachment"
        assert kwargs["object_name"] == export.key

    @pytest.mark.django_db
    def test_unfinished_exports_have_no_download(self, workspace, people):
        export = export_by(workspace, people["hana"], status="processing")
        response = client_for(people["hana"]).get(
            f"/api/workspaces/{workspace.slug}/export-issues/{export.id}/download/"
        )
        assert response.status_code == 400

    @pytest.mark.django_db
    def test_the_export_is_stored_privately_without_a_link(self, workspace, people, settings):
        from plane.bgtasks.export_task import upload_to_s3

        export = export_by(workspace, people["hana"], status="processing")
        settings.USE_MINIO = True
        client = mock.Mock()
        with mock.patch("plane.bgtasks.export_task.boto3.client", return_value=client):
            upload_to_s3(io.BytesIO(b"zip"), workspace.id, str(export.token), workspace.slug)
        extra = client.upload_fileobj.call_args.kwargs["ExtraArgs"]
        assert "ACL" not in extra
        client.generate_presigned_url.assert_not_called()
        export.refresh_from_db()
        assert (export.status, export.url) == ("completed", "") and export.key


@pytest.mark.contract
class TestStartingExports:
    @pytest.mark.django_db
    def test_start_list_and_link_failures(self, workspace, people):
        from plane.db.models import ExporterHistory

        client = client_for(people["admin"])
        url = f"/api/workspaces/{workspace.slug}/export-issues/"
        assert client.post(url, {"provider": "pdf"}, format="json").status_code == 400
        with mock.patch("plane.app.views.exporter.base.issue_export_task.delay") as queued:
            started = client.post(url, {"provider": "csv"}, format="json")
        assert started.status_code == 200 and queued.called
        assert client.get(url).status_code == 400  # paging is required
        assert client.get(url, {"per_page": 10, "cursor": "10:0:0"}).status_code == 200
        export = ExporterHistory.objects.filter(workspace=workspace).latest("created_at")
        ExporterHistory.objects.filter(pk=export.pk).update(status="completed", key="exports/x.csv")
        with mock.patch("plane.app.views.exporter.base.S3Storage") as storage:
            storage.return_value.generate_presigned_url.return_value = None
            response = client.get(f"{url}{export.id}/download/")
        assert response.status_code == 503
