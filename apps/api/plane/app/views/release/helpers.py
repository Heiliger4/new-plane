# Python imports
from collections import defaultdict

# Django imports
from django.db.models import Count
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework.exceptions import NotFound, PermissionDenied

# Module imports
from plane.utils.permissions.guest_share import guest_visible_q
from plane.db.models import Issue, Project, ProjectMember, ProjectRelease, ProjectReleaseIssue, ProjectReleaseLabel
from plane.db.models.project import ROLE
from plane.db.models.state import StateGroup
from plane.utils.grouper import issue_queryset_grouper


def get_project_with_releases(slug, project_id):
    """Return the project, refusing access when the project has not enabled releases."""
    project = get_object_or_404(Project, pk=project_id, workspace__slug=slug, archived_at__isnull=True)
    if not project.release_view:
        raise PermissionDenied("Releases are not enabled for this project.")
    return project


def is_project_guest(user, project_id):
    role = (
        ProjectMember.objects.filter(member=user, project_id=project_id, is_active=True)
        .values_list("role", flat=True)
        .first()
    )
    return role == ROLE.GUEST.value


def release_queryset(slug, project_id, user):
    """Releases of one project. Guests only ever see shipped releases."""
    queryset = ProjectRelease.objects.filter(workspace__slug=slug, project_id=project_id)
    if is_project_guest(user, project_id):
        queryset = queryset.filter(status=ProjectRelease.Status.RELEASED)
    return queryset


def get_release(slug, project_id, release_id, user):
    """
    Fetch a release strictly inside the given workspace and project.
    A release id that belongs to another project resolves to 404, never to that project's data.
    """
    get_project_with_releases(slug, project_id)
    release = release_queryset(slug, project_id, user).filter(pk=release_id).first()
    if release is None:
        raise NotFound("Release not found.")
    return release


def scope_issue_queryset(release, user=None):
    """Active work items in the release scope. Guests without full access only see work items they created."""
    queryset = Issue.issue_objects.filter(
        project_id=release.project_id,
        issue_releases__release_id=release.id,
        issue_releases__deleted_at__isnull=True,
    ).distinct()
    if user is not None and is_project_guest(user, release.project_id) and not release.project.guest_view_all_features:
        queryset = queryset.filter(guest_visible_q(user))
    return queryset


def progress_by_release(release_ids):
    """{release_id: {group: count}} using one grouped query over the scope of every release."""
    counts = defaultdict(lambda: defaultdict(int))
    rows = (
        ProjectReleaseIssue.objects.filter(
            release_id__in=release_ids,
            issue__in=Issue.issue_objects.all(),
        )
        .values("release_id", "issue__state__group")
        .annotate(total=Count("issue_id", distinct=True))
    )
    for row in rows:
        counts[row["release_id"]][row["issue__state__group"]] += row["total"]
    return counts


def build_progress(group_counts):
    total = sum(group_counts.values())
    completed = group_counts.get(StateGroup.COMPLETED.value, 0)
    cancelled = group_counts.get(StateGroup.CANCELLED.value, 0)
    return {
        "total_issues": total,
        "completed_issues": completed,
        "cancelled_issues": cancelled,
        "pending_issues": total - completed - cancelled,
        "progress": round(completed * 100 / total) if total else 0,
    }


def serialize_releases(releases, include_changelog=False):
    releases = list(releases)
    if not releases:
        return []
    release_ids = [release.id for release in releases]

    labels_by_release = defaultdict(list)
    for release_id, label_id in ProjectReleaseLabel.objects.filter(release_id__in=release_ids).values_list(
        "release_id", "label_id"
    ):
        labels_by_release[release_id].append(str(label_id))

    progress = progress_by_release(release_ids)

    data = []
    for release in releases:
        item = {
            "id": str(release.id),
            "name": release.name,
            "description_html": release.description_html,
            "status": release.status,
            "tag": release.tag,
            "target_date": release.target_date,
            "actual_date": release.actual_date,
            "lead_id": str(release.lead_id) if release.lead_id else None,
            "label_ids": labels_by_release.get(release.id, []),
            "sort_order": release.sort_order,
            "project_id": str(release.project_id),
            "workspace_id": str(release.workspace_id),
            "created_by": str(release.created_by_id) if release.created_by_id else None,
            "created_at": release.created_at,
            "updated_at": release.updated_at,
            **build_progress(progress.get(release.id, {})),
        }
        if include_changelog:
            item["changelog_html"] = release.changelog_html
        data.append(item)
    return data


def serialize_scope_issues(issues):
    issues = issue_queryset_grouper(issues, None, None)
    return list(
        issues.order_by("sequence_id").values(
            "id",
            "name",
            "sequence_id",
            "project_id",
            "project__identifier",
            "state_id",
            "state__group",
            "priority",
            "target_date",
            "completed_at",
            "assignee_ids",
            "label_ids",
        )
    )
