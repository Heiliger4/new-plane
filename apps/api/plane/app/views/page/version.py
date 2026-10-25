# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import Page, PageVersion
from ..base import BaseAPIView
from plane.app.serializers import PageVersionSerializer, PageVersionDetailSerializer
from plane.app.permissions import ProjectPagePermission
from plane.utils.content_validator import validate_html_content

from .share import can_edit_project_page, view_only_response

# commits kept per page (the oldest go first); see cleanup_task.get_page_versions_queryset
MAX_COMMITS_PER_PAGE = 100


class PageVersionEndpoint(BaseAPIView):
    permission_classes = [ProjectPagePermission]

    def get(self, request, slug, project_id, page_id, pk=None):
        # Check if pk is provided
        if pk:
            # Return a single page version. Scope to an *active* ProjectPage link
            # for the URL project so a page belonging to (or removed from)
            # another project cannot be read via this endpoint (GHSA-g49r /
            # GHSA-ghcr). The active-link partial-unique constraint keeps the
            # join to a single row; distinct() is a defensive guard so the
            # page__project_pages join can never make get() raise
            # MultipleObjectsReturned (a 500).
            page_version = (
                PageVersion.objects.filter(
                    workspace__slug=slug,
                    page__project_pages__project_id=project_id,
                    page__project_pages__deleted_at__isnull=True,
                    page_id=page_id,
                    pk=pk,
                    is_committed=True,
                )
                .distinct()
                .get()
            )
            # Serialize the page version
            serializer = PageVersionDetailSerializer(page_version)
            return Response(serializer.data, status=status.HTTP_200_OK)
        # Return all page versions scoped to an active ProjectPage link for the
        # URL project (defense in depth).
        page_versions = PageVersion.objects.filter(
            workspace__slug=slug,
            page__project_pages__project_id=project_id,
            page__project_pages__deleted_at__isnull=True,
            page_id=page_id,
            is_committed=True,
        ).order_by("-created_at")
        # Serialize the page versions
        serializer = PageVersionSerializer(page_versions, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, slug, project_id, page_id):
        """Commit the page: what it says now becomes a version in its history (with an optional note)."""
        page = Page.objects.get(
            pk=page_id,
            workspace__slug=slug,
            project_pages__project_id=project_id,
            project_pages__deleted_at__isnull=True,
        )
        if not can_edit_project_page(request.user, page, slug, project_id):
            return view_only_response()

        # what the editor showed when the person committed (the stored page can lag a few seconds behind it)
        description_html = page.description_html
        submitted = request.data.get("description_html")
        if submitted:
            is_valid, _, sanitized = validate_html_content(str(submitted))
            if not is_valid:
                return Response({"error": "The page content isn't valid."}, status=status.HTTP_400_BAD_REQUEST)
            description_html = sanitized if sanitized is not None else str(submitted)
        same_as_stored = description_html == page.description_html

        last = PageVersion.objects.filter(page_id=page_id, is_committed=True).order_by("-created_at").first()
        if last is not None and last.description_html == description_html:
            return Response({"error": "Nothing has changed since the last commit."}, status=status.HTTP_400_BAD_REQUEST)

        version = PageVersion.objects.create(
            page_id=page_id,
            workspace_id=page.workspace_id,
            owned_by=request.user,
            description_html=description_html,
            # the editor's binary and JSON match only when the stored page is what was committed
            description_json=page.description_json if same_as_stored else {},
            description_binary=page.description_binary if same_as_stored else None,
            is_committed=True,
            message=str(request.data.get("message") or "").strip()[:255],
        )
        stale = PageVersion.objects.filter(page_id=page_id, is_committed=True).order_by("-created_at")[
            MAX_COMMITS_PER_PAGE:
        ]
        PageVersion.objects.filter(pk__in=list(stale.values_list("pk", flat=True))).delete()
        return Response(PageVersionSerializer(version).data, status=status.HTTP_201_CREATED)
