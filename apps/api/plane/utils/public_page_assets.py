"""
Images of a page shared through a public link. The person reading has no account, so the usual asset endpoints
(which check workspace and project membership) refuse them. The share link's token stands in for that check, and
only for files the shared page itself shows: an asset id that isn't in the page's content is not found, so the
token can't be used to read anything else in the workspace.
"""

# Django imports
from django.http import HttpResponseRedirect

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import FileAsset
from plane.settings.storage import S3Storage

NOT_FOUND = {"error": "The requested asset could not be found."}


def public_page_asset_response(request, workspace_id, html, asset_id):
    """A redirect to the image's file, when `asset_id` is one of the images in the shared page's `html`."""
    asset_id = str(asset_id)
    if asset_id not in (html or ""):
        return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
    asset = FileAsset.objects.filter(pk=asset_id, workspace_id=workspace_id, is_uploaded=True).first()
    if asset is None:
        return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
    signed_url = S3Storage(request=request).generate_presigned_url(object_name=asset.asset.name)
    if not signed_url:
        return Response(NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
    return HttpResponseRedirect(signed_url)
