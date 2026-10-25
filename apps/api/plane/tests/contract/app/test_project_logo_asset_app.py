"""Custom project logos are small .ico files, served like other public images."""

from unittest import mock

import pytest
from rest_framework import status

from plane.db.models import FileAsset


@pytest.mark.contract
class TestProjectLogoUpload:
    @pytest.mark.django_db
    def test_only_small_ico_files_are_accepted(self, session_client, workspace):
        url = f"/api/assets/v2/workspaces/{workspace.slug}/"
        base = {"entity_type": "PROJECT_LOGO", "entity_identifier": ""}

        png = session_client.post(url, {**base, "name": "logo.png", "type": "image/png", "size": 1000}, format="json")
        assert png.status_code == status.HTTP_400_BAD_REQUEST
        big = session_client.post(
            url, {**base, "name": "logo.ico", "type": "image/x-icon", "size": 600 * 1024}, format="json"
        )
        assert big.status_code == status.HTTP_400_BAD_REQUEST

        with mock.patch("plane.app.views.asset.v2.S3Storage") as storage:
            storage.return_value.generate_presigned_post.return_value = {"url": "x", "fields": {}}
            response = session_client.post(
                url, {**base, "name": "logo.ico", "type": "image/vnd.microsoft.icon", "size": 4000}, format="json"
            )
        assert response.status_code == status.HTTP_200_OK
        asset = FileAsset.objects.get(pk=response.data["asset_id"])
        # a workspace-level image with a public static URL, so every list can show it
        assert asset.project_id is None
        assert response.data["asset_url"] == f"/api/assets/v2/static/{asset.id}/"
