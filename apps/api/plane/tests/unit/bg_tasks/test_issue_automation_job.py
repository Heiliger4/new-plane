"""Nightly automation (auto-archive, auto-close) and deletion (cascading soft delete, permanent delete)."""

from datetime import timedelta
from unittest import mock

import pytest
from django.utils import timezone

from plane.bgtasks.deletion_task import hard_delete, soft_delete_related_objects
from plane.bgtasks.issue_automation_task import archive_and_close_old_issues
from plane.db.models import Issue, IssueComment, Label, Project, State, Workspace


@pytest.fixture(autouse=True)
def no_history_tasks():
    with mock.patch("plane.bgtasks.issue_automation_task.issue_activity.delay") as delay:
        yield delay


def old(issue, days):
    Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now() - timedelta(days=days))


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Auto", identifier="AUT", workspace=workspace, created_by=create_user, archive_in=1, close_in=1
    )
    states = {
        group: State.objects.create(name=group.title(), project=project, workspace=workspace, group=group)
        for group in ("unstarted", "completed", "cancelled")
    }
    return project, states


@pytest.mark.unit
class TestAutomation:
    @pytest.mark.django_db
    def test_old_finished_work_is_archived(self, project, no_history_tasks):
        project, states = project
        done = Issue.objects.create(name="Done long ago", project=project, state=states["completed"])
        fresh = Issue.objects.create(name="Done today", project=project, state=states["completed"])
        old(done, 40)
        archive_and_close_old_issues()
        assert Issue.objects.get(pk=done.pk).archived_at is not None
        assert Issue.objects.get(pk=fresh.pk).archived_at is None
        assert no_history_tasks.called

    @pytest.mark.django_db
    def test_stale_open_work_is_closed_in_its_own_project(self, project, workspace, create_user):
        project, states = project
        # a cancelled state in another workspace, created first: it must never be used
        other_ws = Workspace.objects.create(name="Other", owner=create_user, slug="other-auto")
        other = Project.objects.create(name="Other", identifier="OTH", workspace=other_ws)
        State.objects.create(name="Elsewhere", project=other, workspace=other_ws, group="cancelled")
        Project.objects.filter(pk=project.pk).update(default_state=None)
        stale = Issue.objects.create(name="Forgotten", project=project, state=states["unstarted"])
        old(stale, 40)
        archive_and_close_old_issues()
        assert Issue.objects.get(pk=stale.pk).state_id == states["cancelled"].id

    @pytest.mark.django_db
    def test_closes_to_the_chosen_state(self, project):
        project, states = project
        Project.objects.filter(pk=project.pk).update(default_state=states["completed"])
        stale = Issue.objects.create(name="Forgotten", project=project, state=states["unstarted"])
        old(stale, 40)
        archive_and_close_old_issues()
        assert Issue.objects.get(pk=stale.pk).state_id == states["completed"].id

    @pytest.mark.django_db
    def test_no_cancelled_state_means_nothing_is_closed(self, project):
        project, states = project
        Project.objects.filter(pk=project.pk).update(default_state=None)
        State.objects.filter(pk=states["cancelled"].pk).delete()
        stale = Issue.objects.create(name="Forgotten", project=project, state=states["unstarted"])
        old(stale, 40)
        archive_and_close_old_issues()
        assert Issue.objects.get(pk=stale.pk).state_id == states["unstarted"].id


@pytest.mark.unit
class TestDeletion:
    @pytest.mark.django_db
    def test_soft_delete_cascades(self, project, create_user):
        project, states = project
        issue = Issue.objects.create(name="Child", project=project, state=states["unstarted"])
        comment = IssueComment.objects.create(issue=issue, project=project, comment_html="<p>x</p>", actor=create_user)
        Label.objects.create(name="tag", project=project, workspace=project.workspace)
        soft_delete_related_objects("db", "project", project.pk)
        assert Project.all_objects.get(pk=project.pk).deleted_at is not None
        assert Issue.all_objects.get(pk=issue.pk).deleted_at is not None
        assert IssueComment.all_objects.get(pk=comment.pk).deleted_at is not None

    @pytest.mark.django_db
    def test_missing_objects_are_ignored(self):
        soft_delete_related_objects("db", "project", "00000000-0000-0000-0000-000000000000")

    @pytest.mark.django_db
    def test_permanent_delete_after_the_waiting_period(self, project, settings):
        project, states = project
        settings.HARD_DELETE_AFTER_DAYS = 30
        gone = Issue.objects.create(name="Gone", project=project, state=states["unstarted"])
        recent = Issue.objects.create(name="Recently deleted", project=project, state=states["unstarted"])
        Issue.all_objects.filter(pk=gone.pk).update(deleted_at=timezone.now() - timedelta(days=60))
        Issue.all_objects.filter(pk=recent.pk).update(deleted_at=timezone.now() - timedelta(days=1))
        hard_delete()
        assert not Issue.all_objects.filter(pk=gone.pk).exists()
        assert Issue.all_objects.filter(pk=recent.pk).exists()
