# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.release import ProjectReleaseChangelogSerializer, ProjectReleaseWriteSerializer
from plane.db.models import Issue, ProjectRelease, ProjectReleaseIssue, ProjectReleaseLabel
from plane.utils.exception_logger import log_exception
from plane.utils.permissions.work_items import is_project_admin, project_admin_denied_response

from .. import BaseAPIView
from .helpers import (
    get_project_with_releases,
    get_release,
    release_queryset,
    scope_issue_queryset,
    serialize_releases,
    serialize_scope_issues,
)

PROJECT_SCOPE_ERROR = "Work item must belong to the same project as the release."


def sync_release_labels(release, label_ids, actor):
    current_ids = {
        str(label_id)
        for label_id in ProjectReleaseLabel.objects.filter(release=release).values_list("label_id", flat=True)
    }
    target_ids = {str(label_id) for label_id in label_ids}
    removed_ids = current_ids - target_ids
    added_ids = target_ids - current_ids
    if removed_ids:
        ProjectReleaseLabel.objects.filter(release=release, label_id__in=removed_ids).delete(soft=False)
    if added_ids:
        ProjectReleaseLabel.objects.bulk_create(
            [
                ProjectReleaseLabel(
                    release=release,
                    label_id=label_id,
                    project_id=release.project_id,
                    workspace_id=release.workspace_id,
                    created_by=actor,
                )
                for label_id in added_ids
            ],
            ignore_conflicts=True,
        )


def on_release_shipped(release_id):
    """Fire the performance module's zero-bug release rule once the release is committed as released."""
    from plane.bgtasks.release_task import process_release_shipped

    try:
        process_release_shipped.delay(str(release_id))
    except Exception as e:
        log_exception(e)


class ProjectReleaseEndpoint(BaseAPIView):
    """CRUD for project releases. Members create and edit, admins delete, guests read shipped releases."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, release_id=None):
        if release_id:
            release = get_release(slug, project_id, release_id, request.user)
            return Response(serialize_releases([release], include_changelog=True)[0], status=status.HTTP_200_OK)
        get_project_with_releases(slug, project_id)
        releases = release_queryset(slug, project_id, request.user).order_by("sort_order", "-created_at")
        return Response(serialize_releases(releases), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_project_with_releases(slug, project_id)
        serializer = ProjectReleaseWriteSerializer(data=request.data, context={"project_id": project_id})
        serializer.is_valid(raise_exception=True)

        validated = dict(serializer.validated_data)
        label_ids = validated.pop("label_ids", [])
        lead_id = validated.pop("lead_id", None)
        if validated.get("status") == ProjectRelease.Status.RELEASED and not validated.get("actual_date"):
            validated["actual_date"] = timezone.now().date()

        with transaction.atomic():
            release = ProjectRelease.objects.create(project=project, lead_id=lead_id, **validated)
            sync_release_labels(release, label_ids, request.user)

        return Response(serialize_releases([release], include_changelog=True)[0], status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, release_id):
        release = get_release(slug, project_id, release_id, request.user)
        serializer = ProjectReleaseWriteSerializer(
            release, data=request.data, partial=True, context={"project_id": project_id}
        )
        serializer.is_valid(raise_exception=True)

        validated = dict(serializer.validated_data)
        label_ids = validated.pop("label_ids", None)
        has_lead = "lead_id" in validated
        lead_id = validated.pop("lead_id", None)

        previous_status = release.status
        new_status = validated.get("status", previous_status)
        if new_status != previous_status and "actual_date" not in validated:
            # The actual date is recorded when the release ships and cleared when it is reopened or cancelled.
            validated["actual_date"] = timezone.now().date() if new_status == ProjectRelease.Status.RELEASED else None
        shipped = previous_status != ProjectRelease.Status.RELEASED and new_status == ProjectRelease.Status.RELEASED

        with transaction.atomic():
            for field, value in validated.items():
                setattr(release, field, value)
            if has_lead:
                release.lead_id = lead_id
            release.save()
            if label_ids is not None:
                sync_release_labels(release, label_ids, request.user)
            if shipped:
                transaction.on_commit(lambda: on_release_shipped(release.id))

        return Response(serialize_releases([release], include_changelog=True)[0], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, release_id):
        release = get_release(slug, project_id, release_id, request.user)
        # Soft delete; the scope and label links are soft deleted by the cascade task. Work items are untouched.
        release.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectReleaseIssueEndpoint(BaseAPIView):
    """The work items in a release scope. Only work items from the release's own project can be added."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, release_id):
        release = get_release(slug, project_id, release_id, request.user)
        return Response(serialize_scope_issues(scope_issue_queryset(release, request.user)), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, release_id):
        release = get_release(slug, project_id, release_id, request.user)
        issue_ids = request.data.get("issue_ids", [])
        if not isinstance(issue_ids, list) or not issue_ids:
            return Response({"error": "issue_ids must be a non-empty list."}, status=status.HTTP_400_BAD_REQUEST)
        issue_ids = list(dict.fromkeys(str(issue_id) for issue_id in issue_ids))

        try:
            valid_ids = {
                str(issue_id)
                for issue_id in Issue.issue_objects.filter(
                    id__in=issue_ids, project_id=release.project_id, workspace__slug=slug
                ).values_list("id", flat=True)
            }
        except Exception:
            return Response({"error": "issue_ids must be valid ids."}, status=status.HTTP_400_BAD_REQUEST)
        if len(valid_ids) != len(issue_ids):
            return Response({"error": PROJECT_SCOPE_ERROR}, status=status.HTTP_400_BAD_REQUEST)

        ProjectReleaseIssue.objects.bulk_create(
            [
                ProjectReleaseIssue(
                    release=release,
                    issue_id=issue_id,
                    project_id=release.project_id,
                    workspace_id=release.workspace_id,
                    created_by=request.user,
                )
                for issue_id in issue_ids
            ],
            ignore_conflicts=True,
        )
        return Response(serialize_releases([release])[0], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, release_id, issue_id):
        release = get_release(slug, project_id, release_id, request.user)
        # Unlinking never touches the work item itself.
        ProjectReleaseIssue.objects.filter(release=release, issue_id=issue_id).delete(soft=False)
        return Response(serialize_releases([release])[0], status=status.HTTP_200_OK)


class ProjectReleaseChangelogEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, release_id):
        release = get_release(slug, project_id, release_id, request.user)
        return Response(ProjectReleaseChangelogSerializer(release).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, release_id):
        release = get_release(slug, project_id, release_id, request.user)
        serializer = ProjectReleaseChangelogSerializer(
            release, data={"changelog_html": request.data.get("changelog_html", "")}, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class IssueReleaseEndpoint(BaseAPIView):
    """The releases one work item belongs to, for the Releases property on the work item."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        get_project_with_releases(slug, project_id)
        release_ids = ProjectReleaseIssue.objects.filter(
            issue_id=issue_id, project_id=project_id, release__in=release_queryset(slug, project_id, request.user)
        ).values_list("release_id", flat=True)
        return Response({"release_ids": [str(release_id) for release_id in release_ids]}, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        """Replace the releases of a work item with `release_ids` (a work item can be in several releases)."""
        if not is_project_admin(request.user, slug, project_id):
            return project_admin_denied_response()
        get_project_with_releases(slug, project_id)
        issue = Issue.issue_objects.filter(pk=issue_id, project_id=project_id, workspace__slug=slug).first()
        if issue is None:
            return Response({"error": "Work item not found."}, status=status.HTTP_404_NOT_FOUND)

        release_ids = request.data.get("release_ids", [])
        if not isinstance(release_ids, list):
            return Response({"error": "release_ids must be a list."}, status=status.HTTP_400_BAD_REQUEST)
        target_ids = set(dict.fromkeys(str(release_id) for release_id in release_ids))
        try:
            valid_ids = {
                str(release_id)
                for release_id in ProjectRelease.objects.filter(
                    id__in=target_ids, project_id=project_id, workspace__slug=slug
                ).values_list("id", flat=True)
            }
        except Exception:
            return Response({"error": "release_ids must be valid ids."}, status=status.HTTP_400_BAD_REQUEST)
        if valid_ids != target_ids:
            return Response(
                {"error": "Every release must belong to the work item's project."}, status=status.HTTP_400_BAD_REQUEST
            )

        current_ids = {
            str(release_id)
            for release_id in ProjectReleaseIssue.objects.filter(issue=issue).values_list("release_id", flat=True)
        }
        with transaction.atomic():
            removed_ids = current_ids - target_ids
            if removed_ids:
                ProjectReleaseIssue.objects.filter(issue=issue, release_id__in=removed_ids).delete(soft=False)
            ProjectReleaseIssue.objects.bulk_create(
                [
                    ProjectReleaseIssue(
                        release_id=release_id,
                        issue=issue,
                        project_id=issue.project_id,
                        workspace_id=issue.workspace_id,
                        created_by=request.user,
                    )
                    for release_id in target_ids - current_ids
                ],
                ignore_conflicts=True,
            )
        return Response({"release_ids": sorted(target_ids)}, status=status.HTTP_200_OK)


class ProjectReleaseIssueMapEndpoint(BaseAPIView):
    """
    Every (work item, release) link of a project as {issue_id: [release_id, ...]}. The work item layouts read the
    Releases property from this map instead of every work item query carrying the release ids.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        get_project_with_releases(slug, project_id)
        links = ProjectReleaseIssue.objects.filter(
            project_id=project_id,
            workspace__slug=slug,
            release__in=release_queryset(slug, project_id, request.user),
        ).values_list("issue_id", "release_id")
        issue_map = {}
        for issue_id, release_id in links:
            issue_map.setdefault(str(issue_id), []).append(str(release_id))
        return Response(issue_map, status=status.HTTP_200_OK)
