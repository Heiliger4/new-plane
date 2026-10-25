# Third party imports
from celery import shared_task

# Module imports
from plane.db.models import Issue, ProjectRelease
from plane.db.models.state import StateGroup
from plane.utils.exception_logger import log_exception
from plane.utils.performance.points import allocate_release_points


def shipped_issue_ids(release):
    """Work items that actually shipped with the release: completed and still in its scope."""
    return list(
        Issue.issue_objects.filter(
            project_id=release.project_id,
            issue_releases__release_id=release.id,
            issue_releases__deleted_at__isnull=True,
            state__group=StateGroup.COMPLETED.value,
        )
        .distinct()
        .values_list("id", flat=True)
    )


def award_release_points(release):
    """ZERO_BUGS_IN_RELEASE for a released release. Awards are de-duplicated per release and developer."""
    if release.status != ProjectRelease.Status.RELEASED:
        return []
    return allocate_release_points(
        release.workspace_id,
        str(release.id),
        shipped_issue_ids(release),
        reason=f"Release {release.name} shipped with zero bugs",
    )


@shared_task
def process_release_shipped(release_id):
    try:
        release = ProjectRelease.objects.filter(pk=release_id).first()
        if release is None:
            return
        award_release_points(release)
    except Exception as e:
        log_exception(e)
