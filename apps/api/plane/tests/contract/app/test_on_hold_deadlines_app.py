# ruff: noqa: F811 (the deadline-approval fixtures are imported and used here as pytest fixtures)
"""Time on hold doesn't count: it moves the deadline on, leaves the days late out, chases nobody, stops the timer."""

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.db.models import DelayCase, Issue, IssueActivity, State, StateTimerConfig
from plane.utils.deadlines import cases
from plane.utils.deadlines.detection import check_workspace
from plane.utils.deadlines.on_hold import days_late, deadline_after_holds, hold_periods
from plane.utils.performance.timer import resolve_timer_action

# the deadline-approval setup (a project with a developer, lead, director and CTO, and the daily check's setting)
from .test_deadline_approvals_app import FUTURE, late_item, no_background_tasks, org  # noqa: F401


def held_state(org):
    return State.objects.create(
        name="Internal On Hold", project=org["project"], group="on_hold", system_key="internal_on_hold"
    )


def move(issue, old_state, new_state, days_ago):
    """A state change on record `days_ago` days ago."""
    activity = IssueActivity.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        verb="updated",
        field="state",
        old_value=old_state.name,
        new_value=new_state.name,
        old_identifier=old_state.id,
        new_identifier=new_state.id,
    )
    IssueActivity.objects.filter(pk=activity.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
    Issue.objects.filter(pk=issue.pk).update(state=new_state)
    issue.refresh_from_db()


def created_days_ago(issue, days):
    Issue.objects.filter(pk=issue.pk).update(created_at=timezone.now() - timedelta(days=days))
    issue.refresh_from_db()


@pytest.mark.contract
class TestOnHoldTime:
    @pytest.mark.django_db
    def test_days_on_hold_move_the_deadline_on_so_nothing_opens(self, org):
        held = held_state(org)
        # due 2 days ago, but it spent 5 days on hold (8 to 3 days ago) since its deadline was set
        issue = late_item(org, days_late=2)
        created_days_ago(issue, 20)
        move(issue, org["state"], held, days_ago=8)
        move(issue, held, org["state"], days_ago=3)
        assert deadline_after_holds(issue, issue.target_date) == issue.target_date + timedelta(days=5)
        check_workspace(org["setting"])
        assert not DelayCase.objects.exists()

    @pytest.mark.django_db
    def test_late_beyond_the_days_on_hold_still_opens_against_the_moved_deadline(self, org):
        held = held_state(org)
        issue = late_item(org, days_late=6)
        created_days_ago(issue, 20)
        move(issue, org["state"], held, days_ago=12)
        move(issue, held, org["state"], days_ago=10)
        check_workspace(org["setting"])
        case = DelayCase.objects.get(issue=issue)
        assert case.missed_date == issue.target_date + timedelta(days=2)
        assert case.days_late == 4

    @pytest.mark.django_db
    def test_days_on_hold_after_the_miss_are_not_counted_late(self, org):
        held = held_state(org)
        issue = late_item(org, days_late=10)
        created_days_ago(issue, 30)
        # missed 10 days ago, then on hold for the last 6 days
        move(issue, org["state"], held, days_ago=6)
        periods = hold_periods(issue)
        assert days_late(issue, issue.target_date, timezone.localdate(), periods) == 4

    @pytest.mark.django_db
    def test_a_work_item_on_hold_now_is_not_chased(self, org):
        held = held_state(org)
        issue = late_item(org, days_late=3)
        check_workspace(org["setting"])
        case = DelayCase.objects.get(issue=issue)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        move(issue, org["state"], held, days_ago=0)
        DelayCase.objects.filter(pk=case.pk).update(step_due_at=timezone.now() - timedelta(hours=1))
        assert check_workspace(org["setting"])["escalated"] == 0

    @pytest.mark.django_db
    def test_on_hold_stops_the_timer_whichever_state_the_project_stops_it_on(self, org):
        held = held_state(org)
        done = State.objects.create(name="Done", project=org["project"], group="completed")
        StateTimerConfig.objects.create(state=done, project=org["project"], is_timer_stop=True)
        assert resolve_timer_action(held) == "stop"
