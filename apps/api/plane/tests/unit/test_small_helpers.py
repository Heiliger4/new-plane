"""Small helpers: a failed KPI calculation, work item record names, analytics axis checks."""

from datetime import date
from unittest import mock

import pytest

from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueBlocker,
    IssueComment,
    IssueLink,
    IssueMention,
    IssueRelation,
    IssueSubscriber,
    KPICalculationRun,
    KPICalculationStatus,
    Project,
    State,
)


@pytest.fixture
def items(db, workspace, create_user):
    project = Project.objects.create(name="Small", identifier="SML", workspace=workspace, created_by=create_user)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    first = Issue.objects.create(name="First", project=project, state=state)
    second = Issue.objects.create(name="Second", project=project, state=state)
    return {"project": project, "state": state, "first": first, "second": second, "user": create_user}


@pytest.mark.unit
class TestFailedKpiCalculation:
    @pytest.mark.django_db
    def test_the_run_is_marked_failed_and_the_lock_released(self, workspace, create_user):
        from plane.utils.kpi_framework import runner

        run, payload = runner.start_run(workspace.id, "manual", date(2026, 9, 15), user=create_user)
        with mock.patch.object(runner, "calculate_workspace", side_effect=RuntimeError("bad data")):
            runner.execute_run(run, payload)
        run = KPICalculationRun.objects.get(pk=run.pk)
        assert run.status == KPICalculationStatus.FAILED and run.error == "bad data" and run.finished_at
        # the lock is free again
        again, again_payload = runner.start_run(workspace.id, "manual", date(2026, 9, 15), user=create_user)
        from plane.utils.kpi_framework.lock import release_lock

        release_lock(workspace.id, again_payload)

    @pytest.mark.django_db
    def test_a_run_that_cant_be_recorded_releases_the_lock(self, workspace):
        from plane.utils.kpi_framework import runner

        with mock.patch.object(runner.KPICalculationRun.objects, "create", side_effect=RuntimeError("no")):
            with pytest.raises(RuntimeError):
                runner.start_run(workspace.id, "manual", date(2026, 9, 15))
        run, payload = runner.start_run(workspace.id, "manual", date(2026, 9, 15))
        from plane.utils.kpi_framework.lock import release_lock

        release_lock(workspace.id, payload)


@pytest.mark.unit
class TestWorkItemRecordNames:
    @pytest.mark.django_db
    def test_names(self, items):
        project, first, second, user = items["project"], items["first"], items["second"], items["user"]
        assert str(IssueBlocker(block=first, blocked_by=second, project=project)) == "First Second"
        assert str(IssueRelation(issue=first, related_issue=second, project=project)) == "First Second"
        assert str(IssueMention(issue=first, mention=user, project=project)) == f"First {user.email}"
        assert str(IssueAssignee(issue=first, assignee=user, project=project)) == f"First {user.email}"
        assert str(IssueLink(issue=first, url="https://x.test", project=project)) == "First https://x.test"
        assert str(IssueSubscriber(issue=first, subscriber=user, project=project)) == f"First {user.email}"
        assert str(IssueComment(issue=first, project=project)) == str(first)
        assert str(items["state"]).startswith("Todo")


@pytest.mark.unit
class TestAnalyticsAxes:
    def test_unknown_axes_are_refused(self):
        from plane.utils.analytics_plot import build_graph_plot, extract_axis

        queryset = Issue.objects.none()
        with pytest.raises(ValueError):
            extract_axis(queryset, "password")
        for x_axis, y_axis, segment in (("password", "issue_count", None), ("priority", "x", None)):
            with pytest.raises(ValueError):
                build_graph_plot(queryset, x_axis, y_axis, segment)
        with pytest.raises(ValueError):
            build_graph_plot(queryset, "priority", "issue_count", "password")

    @pytest.mark.django_db
    def test_a_date_segment_groups_by_month(self, items):
        from plane.utils.analytics_plot import build_graph_plot

        result = build_graph_plot(
            Issue.issue_objects.filter(project=items["project"]), "priority", "issue_count", "created_at"
        )
        assert sum(row["count"] for rows in result.values() for row in rows) == 2
