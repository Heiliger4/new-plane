"""Analytics: charts by every dimension, saved views kept inside their workspace, exports, project analytics."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.db.models import (
    AnalyticView,
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.utils.analytics_plot import VALID_ANALYTICS_FIELDS


@pytest.fixture
def data(db, workspace, create_user):
    project = Project.objects.create(name="Stats", identifier="STA", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    done = State.objects.create(name="Done", project=project, workspace=workspace, group="completed")
    label = Label.objects.create(name="bug", project=project, workspace=workspace)
    cycle = Cycle.objects.create(
        name="S1",
        project=project,
        owned_by=create_user,
        start_date=timezone.now() - timedelta(days=3),
        end_date=timezone.now() + timedelta(days=10),
    )
    module = Module.objects.create(name="M1", project=project)
    items = []
    for n, (state, priority) in enumerate([(todo, "high"), (done, "low"), (todo, "urgent")]):
        issue = Issue.objects.create(
            name=f"Item {n}",
            project=project,
            state=state,
            priority=priority,
            start_date=timezone.now().date(),
            target_date=timezone.now().date() + timedelta(days=5),
            completed_at=timezone.now() if state == done else None,
        )
        IssueLabel.objects.create(issue=issue, label=label, project=project)
        IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project)
        CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)
        ModuleIssue.objects.create(module=module, issue=issue, project=project)
        items.append(issue)

    # another tenant's data, which no chart here may count
    stranger = User.objects.create(email=f"o-{uuid4().hex[:6]}@other.test", username=f"o_{uuid4().hex[:6]}")
    other_ws = Workspace.objects.create(name="Other", owner=stranger, slug=f"other-{uuid4().hex[:6]}")
    WorkspaceMember.objects.create(workspace=other_ws, member=stranger, role=20)
    other = Project.objects.create(name="Other", identifier="OTH", workspace=other_ws)
    other_state = State.objects.create(name="T", project=other, workspace=other_ws, group="unstarted")
    for n in range(4):
        Issue.objects.create(name=f"Theirs {n}", project=other, state=other_state)

    return {
        "project": project,
        "cycle": cycle,
        "module": module,
        "items": items,
        "base": f"/api/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestCharts:
    @pytest.mark.django_db
    @pytest.mark.parametrize("x_axis", VALID_ANALYTICS_FIELDS)
    def test_every_dimension(self, session_client, data, x_axis):
        response = session_client.get(f"{data['base']}/analytics/", {"x_axis": x_axis, "y_axis": "issue_count"})
        assert response.status_code == 200, response.data
        assert response.data["total"] == 3

    @pytest.mark.django_db
    def test_segments_and_estimates(self, session_client, data):
        response = session_client.get(
            f"{data['base']}/analytics/", {"x_axis": "priority", "y_axis": "estimate", "segment": "state_id"}
        )
        assert response.status_code == 200
        segmented = session_client.get(
            f"{data['base']}/analytics/", {"x_axis": "state_id", "y_axis": "issue_count", "segment": "labels__id"}
        )
        assert segmented.status_code == 200 and segmented.data["extras"]["label_details"]

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "params",
        [
            {},
            {"x_axis": "password", "y_axis": "issue_count"},
            {"x_axis": "priority", "y_axis": "secrets"},
            {"x_axis": "priority", "y_axis": "issue_count", "segment": "priority"},
            {"x_axis": "priority", "y_axis": "issue_count", "segment": "owner__password"},
        ],
    )
    def test_bad_dimensions_are_refused(self, session_client, data, params):
        assert session_client.get(f"{data['base']}/analytics/", params).status_code == 400

    @pytest.mark.django_db
    def test_default_analytics_and_project_stats(self, session_client, data):
        assert session_client.get(f"{data['base']}/default-analytics/").status_code == 200
        stats = session_client.get(
            f"{data['base']}/project-stats/",
            {"fields": "total_issues,completed_issues,total_members,total_cycles,total_modules"},
        )
        assert stats.status_code == 200, stats.data

    @pytest.mark.django_db
    def test_export_is_queued_and_mailed(self, session_client, data, create_user):
        with mock.patch("plane.app.views.analytic.base.analytic_export_task.delay") as export:
            response = session_client.post(
                f"{data['base']}/export-analytics/", {"x_axis": "priority", "y_axis": "issue_count"}, format="json"
            )
        assert response.status_code == 200
        assert export.call_args.kwargs["email"] == create_user.email
        assert session_client.post(f"{data['base']}/export-analytics/", {}, format="json").status_code == 400


@pytest.mark.contract
class TestSavedViews:
    @pytest.mark.django_db
    def test_saved_view_counts_only_this_workspace(self, session_client, data):
        created = session_client.post(
            f"{data['base']}/analytic-view/",
            {"name": "By priority", "query": {}, "query_dict": {"x_axis": "priority", "y_axis": "issue_count"}},
            format="json",
        )
        assert created.status_code == 201, created.data
        response = session_client.get(f"{data['base']}/saved-analytic-view/{created.data['id']}/")
        assert response.status_code == 200
        assert response.data["total"] == 3  # not the other workspace's 4

    @pytest.mark.django_db
    def test_stored_queries_cannot_reach_arbitrary_fields(self, session_client, data, workspace):
        # a query that would probe password hashes if it reached the database as-is
        view = AnalyticView.objects.create(
            workspace=workspace,
            name="Probe",
            # the probe matches no one: had it reached the database, the count would drop to 0
            query={"project__workspace__owner__password__startswith": "no-such-hash", "priority": "high"},
            query_dict={"x_axis": "priority", "y_axis": "issue_count"},
        )
        response = session_client.get(f"{data['base']}/saved-analytic-view/{view.id}/")
        assert response.status_code == 200
        assert response.data["total"] == 1  # only the allowed priority filter applied

    @pytest.mark.django_db
    def test_saved_views_with_list_filters_and_bad_axes(self, session_client, data, workspace):
        listed = AnalyticView.objects.create(
            workspace=workspace,
            name="Lists",
            query={"priority": ["high", "urgent"]},
            query_dict={"x_axis": "priority", "y_axis": "issue_count"},
        )
        assert session_client.get(f"{data['base']}/saved-analytic-view/{listed.id}/").data["total"] == 2
        broken = AnalyticView.objects.create(workspace=workspace, name="Bad", query={}, query_dict={"x_axis": "x"})
        assert session_client.get(f"{data['base']}/saved-analytic-view/{broken.id}/").status_code == 400

    @pytest.mark.django_db
    def test_guests_cannot_manage_saved_views(self, data, workspace, api_client):
        uid = uuid4().hex[:6]
        guest = User.objects.create(email=f"g-{uid}@eaglelionsystems.com", username=f"g_{uid}")
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        api_client.force_authenticate(user=guest)
        body = {"name": "x", "query": {}, "query_dict": {}}
        assert api_client.post(f"{data['base']}/analytic-view/", body, format="json").status_code == 403


@pytest.mark.contract
class TestAdvancedAnalytics:
    @pytest.mark.django_db
    @pytest.mark.parametrize("tab", ["overview", "work-items"])
    def test_workspace_tabs(self, session_client, data, tab):
        assert session_client.get(f"{data['base']}/advance-analytics/", {"tab": tab}).status_code == 200

    @pytest.mark.django_db
    def test_workspace_stats_and_charts(self, session_client, data):
        assert session_client.get(f"{data['base']}/advance-analytics/", {"tab": "nope"}).status_code == 400
        assert session_client.get(f"{data['base']}/advance-analytics-stats/").status_code == 200
        for params in (
            {"type": "projects"},
            {"type": "custom-work-items", "x_axis": "PRIORITY", "group_by": "STATES"},
            {"type": "work-items", "date_filter": "last_30_days"},
        ):
            assert session_client.get(f"{data['base']}/advance-analytics-charts/", params).status_code == 200, params

    @pytest.mark.django_db
    def test_project_analytics(self, session_client, data):
        base = f"{data['base']}/projects/{data['project'].id}"
        for scope in ({}, {"cycle_id": str(data["cycle"].id)}, {"module_id": str(data["module"].id)}):
            assert session_client.get(f"{base}/advance-analytics/", scope).status_code == 200, scope
            assert session_client.get(f"{base}/advance-analytics-stats/", scope).status_code == 200, scope
            for params in (
                {"type": "custom-work-items", "x_axis": "PRIORITY", "group_by": "STATES"},
                {"type": "work-items"},
            ):
                chart = session_client.get(f"{base}/advance-analytics-charts/", {**params, **scope})
                assert chart.status_code == 200, (params, scope)


@pytest.mark.contract
class TestAnalyticsPeriodsAndProjects:
    @pytest.mark.django_db
    def test_periods_projects_and_bad_types(self, session_client, data):
        base = data["base"]
        projects = {"project_ids": str(data["project"].id)}
        for period in ("last_7_days", "last_30_days", "last_3_months", "yesterday"):
            params = {"tab": "overview", "date_filter": period, **projects}
            assert session_client.get(f"{base}/advance-analytics/", params).status_code == 200, period
            stats = session_client.get(f"{base}/advance-analytics-stats/", {"date_filter": period, **projects})
            assert stats.status_code == 200, period
            chart = session_client.get(f"{base}/advance-analytics-charts/", {"type": "projects", "date_filter": period})
            assert chart.status_code == 200, period
        assert session_client.get(f"{base}/advance-analytics-stats/", {"type": "nope"}).status_code == 400
        assert session_client.get(f"{base}/advance-analytics-charts/", {"type": "nope"}).status_code == 400
        project = f"{base}/projects/{data['project'].id}"
        assert session_client.get(f"{project}/advance-analytics-stats/", {"type": "nope"}).status_code == 400
        assert session_client.get(f"{project}/advance-analytics-charts/", {"type": "nope"}).status_code == 400
        for period in ("last_7_days", "last_3_months"):
            assert (
                session_client.get(
                    f"{project}/advance-analytics-charts/", {"type": "work-items", "date_filter": period}
                ).status_code
                == 200
            )


@pytest.mark.contract
class TestProjectAnalyticsScopes:
    @pytest.mark.django_db
    def test_periods_and_undated_sprints_and_modules(self, session_client, data, create_user):
        base = f"{data['base']}/projects/{data['project'].id}"
        for period in ("last_7_days", "last_30_days"):
            overview = session_client.get(f"{base}/advance-analytics/", {"date_filter": period})
            assert overview.status_code == 200, period
            chart = session_client.get(
                f"{base}/advance-analytics-charts/",
                {"type": "custom-work-items", "x_axis": "PRIORITY", "group_by": "STATES", "date_filter": period},
            )
            assert chart.status_code == 200, period
        undated = Cycle.objects.create(name="Undated", project=data["project"], owned_by=create_user)
        empty = session_client.get(
            f"{base}/advance-analytics-charts/", {"type": "work-items", "cycle_id": str(undated.id)}
        )
        assert empty.status_code == 200 and empty.data == {"data": [], "schema": {}}
        no_dates = session_client.get(
            f"{base}/advance-analytics-charts/", {"type": "work-items", "module_id": str(data["module"].id)}
        )
        assert no_dates.status_code == 200 and no_dates.data == {"data": [], "schema": {}}
        Module.objects.filter(pk=data["module"].pk).update(
            start_date=timezone.now().date() - timedelta(days=3), target_date=timezone.now().date() + timedelta(days=3)
        )
        dated = session_client.get(
            f"{base}/advance-analytics-charts/", {"type": "work-items", "module_id": str(data["module"].id)}
        )
        assert dated.status_code == 200 and len(dated.data["data"]) == 7
