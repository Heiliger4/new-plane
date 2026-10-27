"""
The work item history (plane.bgtasks.issue_activities_task.issue_activity). The task logs and swallows its own
errors, so every test checks the history entries it wrote.
"""

import json
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import (
    Cycle,
    EstimatePoint,
    Issue,
    IssueActivity,
    IssueComment,
    Label,
    Module,
    Project,
    State,
    User,
)


@pytest.fixture(autouse=True)
def no_notifications():
    with mock.patch("plane.bgtasks.issue_activities_task.notifications.delay") as delay:
        yield delay


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="History", identifier="HIS", workspace=workspace, created_by=create_user)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    doing = State.objects.create(name="Doing", project=project, workspace=workspace, group="started")
    issue = Issue.objects.create(name="Work", project=project, state=todo)
    other = Issue.objects.create(name="Other", project=project, state=todo)
    return {"project": project, "todo": todo, "doing": doing, "issue": issue, "other": other, "actor": create_user}


def run(setup, kind, requested=None, current=None, issue=None, **extra):
    issue_activity(
        type=kind,
        requested_data=json.dumps(requested) if requested is not None else None,
        current_instance=json.dumps(current) if current is not None else None,
        issue_id=str((issue or setup["issue"]).id),
        actor_id=str(setup["actor"].id),
        project_id=str(setup["project"].id),
        epoch=int(timezone.now().timestamp()),
        **extra,
    )


def history(setup, **lookup):
    return IssueActivity.objects.filter(project=setup["project"], **lookup)


@pytest.mark.unit
class TestWorkItemChanges:
    @pytest.mark.django_db
    def test_created_and_deleted(self, setup):
        run(setup, "issue.activity.created", requested={"name": "Work"})
        assert history(setup, verb="created").count() == 1
        run(setup, "issue.activity.deleted", requested={})
        assert history(setup, verb="deleted").count() == 1

    @pytest.mark.django_db
    def test_simple_fields(self, setup):
        before = {
            "name": "Work",
            "priority": "low",
            "description_html": "<p>a</p>",
            "target_date": None,
            "start_date": None,
        }
        after = {
            "name": "Work v2",
            "priority": "high",
            "description_html": "<p>b</p>",
            "target_date": "2026-11-01",
            "start_date": "2026-10-20",
        }
        run(setup, "issue.activity.updated", requested=after, current=before)
        fields = set(history(setup).values_list("field", flat=True))
        assert {"name", "priority", "description", "target_date", "start_date"} <= fields
        assert history(setup, field="priority").get().new_value == "high"

    @pytest.mark.django_db
    def test_dates_cleared(self, setup):
        run(
            setup,
            "issue.activity.updated",
            requested={"target_date": None, "start_date": None},
            current={"target_date": "2026-11-01", "start_date": "2026-10-20"},
        )
        assert history(setup, field="target_date").get().new_value in ("", None)
        assert history(setup, field="start_date").count() == 1

    @pytest.mark.django_db
    def test_state(self, setup):
        run(
            setup,
            "issue.activity.updated",
            requested={"state_id": str(setup["doing"].id)},
            current={"state_id": str(setup["todo"].id)},
        )
        entry = history(setup, field="state").get()
        assert (entry.old_value, entry.new_value) == ("Todo", "Doing")

    @pytest.mark.django_db
    def test_parent_set_and_removed(self, setup):
        run(
            setup,
            "issue.activity.updated",
            requested={"parent_id": str(setup["other"].id)},
            current={"parent_id": None},
        )
        run(
            setup,
            "issue.activity.updated",
            requested={"parent_id": None},
            current={"parent_id": str(setup["other"].id)},
        )
        assert history(setup, field="parent").count() == 2

    @pytest.mark.django_db
    def test_labels_added_and_removed(self, setup):
        project = setup["project"]
        api = Label.objects.create(name="api", project=project, workspace=project.workspace)
        web = Label.objects.create(name="web", project=project, workspace=project.workspace)
        run(
            setup,
            "issue.activity.updated",
            requested={"label_ids": [str(api.id)]},
            current={"label_ids": [str(web.id)]},
        )
        entries = history(setup, field="labels")
        assert set(entries.values_list("new_value", flat=True)) == {"api", ""}
        assert set(entries.values_list("old_value", flat=True)) == {"", "web"}

    @pytest.mark.django_db
    def test_assignees_added_and_removed(self, setup):
        someone = User.objects.create(
            email=f"a-{uuid4().hex[:6]}@eaglelionsystems.com", username=uuid4().hex, first_name="A"
        )
        run(
            setup,
            "issue.activity.updated",
            requested={"assignee_ids": [str(someone.id)]},
            current={"assignee_ids": [str(setup["actor"].id)]},
        )
        assert history(setup, field="assignees").count() == 2

    @pytest.mark.django_db
    def test_estimate(self, setup):
        points = EstimatePoint.objects.filter(estimate__project=setup["project"]).order_by("key")
        run(
            setup,
            "issue.activity.updated",
            requested={"estimate_point": str(points[2].id)},
            current={"estimate_point": str(points[0].id)},
        )
        # named after the scale type: estimate_categories or estimate_points
        entry = history(setup, field="estimate_categories").get()
        assert entry.new_value == points[2].value

    @pytest.mark.django_db
    def test_archive_restore_and_auto_close(self, setup):
        now = timezone.now().isoformat()
        run(setup, "issue.activity.updated", requested={"archived_at": now}, current={"archived_at": None})
        run(setup, "issue.activity.updated", requested={"archived_at": None}, current={"archived_at": now})
        run(
            setup,
            "issue.activity.updated",
            requested={"archived_at": now, "automation": True},
            current={"archived_at": None},
        )
        assert history(setup, field="archived_at").count() == 3
        run(setup, "issue.activity.updated", requested={"closed_to": str(setup["doing"].id)}, current={})
        assert history(setup, field="state").count() == 1

    @pytest.mark.django_db
    def test_unknown_fields_and_bad_project_write_nothing(self, setup):
        run(setup, "issue.activity.updated", requested={"colour": "red"}, current={"colour": "blue"})
        issue_activity(
            type="issue.activity.updated",
            requested_data="{}",
            current_instance="{}",
            issue_id=None,
            actor_id=str(setup["actor"].id),
            project_id="not-a-uuid",
            epoch=0,
        )
        assert history(setup).count() == 0

    @pytest.mark.django_db
    def test_notifications_are_queued_when_asked(self, setup, no_notifications):
        run(setup, "issue.activity.created", requested={"name": "Work"}, notification=True, origin="http://localhost")
        assert no_notifications.called


@pytest.mark.unit
class TestAroundAWorkItem:
    @pytest.mark.django_db
    def test_comments(self, setup):
        comment = IssueComment.objects.create(
            issue=setup["issue"], project=setup["project"], comment_html="<p>Hi</p>", actor=setup["actor"]
        )
        run(setup, "comment.activity.created", requested={"comment_html": "<p>Hi</p>", "id": str(comment.id)})
        run(
            setup,
            "comment.activity.updated",
            requested={"comment_html": "<p>Hello</p>"},
            current={"comment_html": "<p>Hi</p>", "id": str(comment.id)},
        )
        run(
            setup,
            "comment.activity.deleted",
            requested={"comment_id": str(comment.id)},
            current={"comment_html": "<p>Hello</p>", "id": str(comment.id)},
        )
        assert history(setup, field="comment").count() == 3
        # the deleted words are kept, so the notification can say which comment went
        assert history(setup, field="comment", verb="deleted").get().old_value == "<p>Hello</p>"

    @pytest.mark.django_db
    def test_links(self, setup):
        link = {"url": "https://example.com/a", "id": str(uuid4())}
        run(setup, "link.activity.created", requested=link)
        run(setup, "link.activity.updated", requested={"url": "https://example.com/b"}, current=link)
        run(setup, "link.activity.deleted", requested={}, current=link)
        assert history(setup, field="link").count() == 3

    @pytest.mark.django_db
    def test_attachments(self, setup):
        attachment = {"asset": "file.pdf", "id": str(uuid4())}
        run(setup, "attachment.activity.created", requested={}, current=attachment)
        run(setup, "attachment.activity.deleted", requested={}, current=attachment)
        assert history(setup, field="attachment").count() == 2

    @pytest.mark.django_db
    def test_reactions_and_votes(self, setup):
        run(setup, "issue_reaction.activity.created", requested={"reaction": "👍"})
        run(
            setup,
            "issue_reaction.activity.deleted",
            requested={},
            current={"reaction": "👍", "identifier": str(uuid4())},
        )
        comment = IssueComment.objects.create(
            issue=setup["issue"], project=setup["project"], comment_html="<p>Hi</p>", actor=setup["actor"]
        )
        run(setup, "comment_reaction.activity.created", requested={"reaction": "🎉", "comment_id": str(comment.id)})
        run(
            setup,
            "comment_reaction.activity.deleted",
            requested={},
            current={"reaction": "🎉", "comment_id": str(comment.id), "identifier": str(uuid4())},
        )
        run(setup, "issue_vote.activity.created", requested={"vote": 1})
        run(setup, "issue_vote.activity.deleted", requested={}, current={"vote": 1, "identifier": str(uuid4())})
        assert history(setup, field="reaction").count() >= 2
        assert history(setup, field="vote").count() == 2

    @pytest.mark.django_db
    def test_relations(self, setup):
        run(
            setup,
            "issue_relation.activity.created",
            requested={"relation_type": "blocked_by", "issues": [str(setup["other"].id)]},
        )
        assert history(setup, field="blocked_by").count() == 1
        assert history(setup, field="blocking").count() == 1
        run(
            setup,
            "issue_relation.activity.deleted",
            requested={"relation_type": "blocked_by", "related_issue": str(setup["other"].id)},
        )
        assert history(setup, verb="deleted").count() == 2

    @pytest.mark.django_db
    def test_cycles_and_modules(self, setup, create_user):
        project = setup["project"]
        sprint = Cycle.objects.create(
            name="Sprint 1", project=project, workspace=project.workspace, owned_by=create_user
        )
        later = Cycle.objects.create(
            name="Sprint 2", project=project, workspace=project.workspace, owned_by=create_user
        )
        created = json.dumps([{"fields": {"cycle": str(sprint.id), "issue": str(setup["issue"].id)}}])
        moved = [{"old_cycle_id": str(sprint.id), "new_cycle_id": str(later.id), "issue_id": str(setup["other"].id)}]
        run(
            setup,
            "cycle.activity.created",
            requested={},
            current={"created_cycle_issues": created, "updated_cycle_issues": moved},
        )
        run(
            setup,
            "cycle.activity.deleted",
            requested={"cycle_id": str(later.id), "cycle_name": "Sprint 2", "issues": [str(setup["other"].id)]},
        )
        assert history(setup, field="cycles").count() == 3

        module = Module.objects.create(name="Payments", project=project, workspace=project.workspace)
        run(setup, "module.activity.created", requested={"module_id": str(module.id)})
        run(
            setup,
            "module.activity.deleted",
            requested={"module_id": str(module.id)},
            current={"module_name": "Payments"},
        )
        assert history(setup, field="modules").count() == 2

    @pytest.mark.django_db
    def test_drafts_and_intake(self, setup):
        run(setup, "issue_draft.activity.created", requested={"name": "Draft"})
        run(setup, "issue_draft.activity.updated", requested={"is_draft": False}, current={"is_draft": True})
        run(setup, "issue_draft.activity.updated", requested={"name": "Draft 2"}, current={"name": "Draft"})
        run(setup, "issue_draft.activity.deleted", requested={})
        assert history(setup, field="draft").count() >= 2
        run(setup, "intake.activity.created", requested={"status": 1}, current={"status": -2})
        assert history(setup, field="intake").count() == 1
