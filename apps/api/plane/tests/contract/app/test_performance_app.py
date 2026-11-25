"""Contract tests for time tracking, KPIs, point rules and the spotlight (docs/features/additional-features)."""

from datetime import timedelta
from decimal import Decimal
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    CodeReviewLog,
    DeveloperPointLedger,
    DeveloperPointRule,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueLabel,
    IssueTimeTracking,
    IssueTimeTrackingLog,
    KPIDefinition,
    KPIEvaluation,
    KPIPerformanceLevel,
    KPIReward,
    Label,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    StateTimerConfig,
    UnderperformanceFlag,
    User,
    WorkspaceMember,
)


def run_now(task, *args):
    task(*args)


@pytest.fixture(autouse=True)
def synchronous_tasks():
    """Run performance tasks inline and silence unrelated background tasks that need a broker."""
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.time_tracking_signals.enqueue", side_effect=run_now),
        mock.patch("plane.app.views.performance.time_tracking.enqueue", side_effect=run_now),
    ):
        yield


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Perf Project", identifier="PRF", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def members(db, workspace, project):
    result = {}
    for key, role in [("dev", 15), ("dev2", 15), ("lead", 15), ("teamlead", 15), ("guest", 5)]:
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
        result[key] = user
    project.project_lead = result["lead"]
    project.save()
    team = ProjectTeam.objects.create(project=project, name="Core", lead=result["teamlead"])
    ProjectTeamMember.objects.create(team=team, member=result["dev"], project=project)
    return result


@pytest.fixture
def states(db, project):
    return {
        group: State.objects.create(name=group.title(), project=project, workspace=project.workspace, group=group)
        for group in ["backlog", "unstarted", "started", "completed", "cancelled"]
    }


def make_issue(project, state, assignees=(), **kwargs):
    issue = Issue.objects.create(name=kwargs.pop("name", "Item"), project=project, state=state, **kwargs)
    for assignee in assignees:
        IssueAssignee.objects.create(issue=issue, assignee=assignee, project=project)
    return issue


def move(issue, state):
    issue = Issue.objects.get(pk=issue.pk)
    issue.state = state
    issue.save()
    return issue


def project_url(workspace, project, suffix):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def perf_url(workspace, suffix):
    return f"/api/workspaces/{workspace.slug}/performance/{suffix}"


@pytest.mark.contract
class TestStateTimerFlags:
    @pytest.mark.django_db
    def test_single_start_and_stop_state_per_project(self, session_client, workspace, project, states):
        for state in (states["unstarted"], states["started"]):
            response = session_client.patch(
                project_url(workspace, project, f"state-timers/{state.id}/"), {"is_timer_start": True}, format="json"
            )
            assert response.status_code == status.HTTP_200_OK
        for state in (states["cancelled"], states["completed"]):
            session_client.patch(
                project_url(workspace, project, f"state-timers/{state.id}/"), {"is_timer_stop": True}, format="json"
            )

        starts = StateTimerConfig.objects.filter(project=project, is_timer_start=True)
        stops = StateTimerConfig.objects.filter(project=project, is_timer_stop=True)
        assert list(starts.values_list("state_id", flat=True)) == [states["started"].id]
        assert list(stops.values_list("state_id", flat=True)) == [states["completed"].id]

        flags = {row["state_id"]: row for row in response.data["states"]}
        assert flags[str(states["started"].id)]["is_timer_start"] is True

    @pytest.mark.django_db
    def test_state_cannot_both_start_and_stop(self, session_client, workspace, project, states):
        response = session_client.patch(
            project_url(workspace, project, f"state-timers/{states['started'].id}/"),
            {"is_timer_start": True, "is_timer_stop": True},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_members_cannot_configure_flags_but_leads_can(self, workspace, project, members, states):
        url = project_url(workspace, project, f"state-timers/{states['started'].id}/")
        assert client_for(members["dev"]).patch(url, {"is_timer_start": True}, format="json").status_code == 403
        assert client_for(members["guest"]).patch(url, {"is_timer_start": True}, format="json").status_code == 403
        assert client_for(members["lead"]).patch(url, {"is_timer_start": True}, format="json").status_code == 200
        assert client_for(members["teamlead"]).patch(url, {"is_timer_stop": False}, format="json").status_code == 200
        listing = client_for(members["dev"]).get(project_url(workspace, project, "state-timers/"))
        assert listing.status_code == 200
        assert listing.data["can_edit"] is False


@pytest.mark.contract
class TestAutomaticTimer:
    @pytest.mark.django_db
    def test_configured_states_start_and_stop_the_timer(self, workspace, project, members, states):
        StateTimerConfig.objects.create(state=states["unstarted"], project=project, is_timer_start=True)
        StateTimerConfig.objects.create(state=states["cancelled"], project=project, is_timer_stop=True)

        issue = make_issue(project, states["backlog"], [members["dev"]])
        assert not IssueTimeTracking.objects.filter(issue=issue).exists()

        # A "Started" group state is not the configured start state
        issue = move(issue, states["started"])
        assert not IssueTimeTracking.objects.filter(issue=issue).exists()

        issue = move(issue, states["unstarted"])
        tracking = IssueTimeTracking.objects.get(issue=issue)
        assert tracking.is_timer_running is True

        tracking.auto_start_time = timezone.now() - timedelta(hours=2)
        tracking.save()

        # Completed is not the configured stop state either
        issue = move(issue, states["completed"])
        assert IssueTimeTracking.objects.get(issue=issue).is_timer_running is True

        move(issue, states["cancelled"])
        tracking.refresh_from_db()
        assert tracking.is_timer_running is False
        assert 7190 <= tracking.automatic_duration_seconds <= 7210
        events = set(IssueTimeTrackingLog.objects.filter(issue=issue).values_list("event", flat=True))
        assert events == {"TIMER_STARTED", "TIMER_STOPPED"}

    @pytest.mark.django_db
    def test_group_fallback_and_accumulation(self, workspace, project, members, states):
        issue = make_issue(project, states["started"], [members["dev"]])
        tracking = IssueTimeTracking.objects.get(issue=issue)
        tracking.auto_start_time = timezone.now() - timedelta(minutes=30)
        tracking.save()
        issue = move(issue, states["completed"])
        tracking.refresh_from_db()
        first = tracking.automatic_duration_seconds
        assert 1790 <= first <= 1810

        issue = move(issue, states["started"])
        tracking.refresh_from_db()
        tracking.auto_start_time = timezone.now() - timedelta(minutes=10)
        tracking.save()
        move(issue, states["completed"])
        tracking.refresh_from_db()
        assert tracking.automatic_duration_seconds >= first + 590


@pytest.mark.contract
class TestManualOverride:
    @pytest.fixture
    def tracked_issue(self, project, members, states):
        issue = make_issue(project, states["started"], [members["dev"]])
        IssueTimeTracking.objects.filter(issue=issue).update(automatic_duration_seconds=36000)
        return issue

    @pytest.mark.django_db
    def test_members_and_guests_cannot_override(self, workspace, project, members, tracked_issue):
        url = project_url(workspace, project, f"issues/{tracked_issue.id}/time-tracking/")
        for key in ("dev", "guest"):
            response = client_for(members[key]).patch(url, {"manual_duration_seconds": 60}, format="json")
            assert response.status_code == status.HTTP_403_FORBIDDEN
        response = client_for(members["dev"]).get(url)
        assert response.status_code == 200
        assert response.data["can_override"] is False
        assert response.data["tracking"]["effective_duration_seconds"] == 36000

    @pytest.mark.django_db
    @pytest.mark.parametrize("who", ["admin", "lead", "teamlead"])
    def test_leads_and_admins_override_without_touching_automatic_time(
        self, who, session_client, workspace, project, members, tracked_issue
    ):
        client = session_client if who == "admin" else client_for(members[who])
        url = project_url(workspace, project, f"issues/{tracked_issue.id}/time-tracking/")
        response = client.patch(
            url,
            {
                "manual_duration_seconds": 25200,
                "manual_reason": "Paired half the time",
                "automatic_duration_seconds": 1,
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        tracking = response.data["tracking"]
        assert tracking["automatic_duration_seconds"] == 36000
        assert tracking["manual_duration_seconds"] == 25200
        assert tracking["effective_duration_seconds"] == 25200
        assert tracking["is_manually_overridden"] is True
        assert tracking["manual_reason"] == "Paired half the time"

        response = client.patch(url, {"manual_duration_seconds": None}, format="json")
        assert response.data["tracking"]["effective_duration_seconds"] == 36000
        assert response.data["tracking"]["manual_set_by"] is None
        events = list(IssueTimeTrackingLog.objects.filter(issue=tracked_issue).values_list("event", flat=True))
        assert "MANUAL_SET" in events and "MANUAL_CLEARED" in events

        # both show in the work item's activity: the time that counted before and the one that counts now
        activity = list(
            IssueActivity.objects.filter(issue=tracked_issue, field="time_override")
            .order_by("created_at")
            .values_list("verb", "old_value", "new_value", "comment")
        )
        assert activity == [
            ("updated", "36000", "25200", "Paired half the time"),
            ("deleted", "25200", "36000", ""),
        ]


@pytest.fixture
def task_count_kpi(workspace):
    kpi = KPIDefinition.objects.create(
        workspace=workspace, name="Volume", code="VOLUME", metric_type="TASK_COUNT", target_value=Decimal("2")
    )
    low = KPIPerformanceLevel.objects.create(
        workspace=workspace, kpi=kpi, name="Tier 1", min_score=0, max_score=85, is_underperformance=True
    )
    high = KPIPerformanceLevel.objects.create(workspace=workspace, kpi=kpi, name="Tier 2", min_score=Decimal("85.01"))
    KPIReward.objects.create(
        workspace=workspace, performance_level=high, reward_type="SALARY_INCREASE", reward_value="5% Salary Increase"
    )
    return kpi, low, high


@pytest.mark.contract
class TestKPIConfiguration:
    @pytest.mark.django_db
    def test_only_admins_configure_kpis(self, session_client, workspace, members):
        payload = {"name": "Volume", "code": "volume", "metric_type": "TASK_COUNT", "target_value": "10"}
        for key in ("dev", "lead", "teamlead"):
            response = client_for(members[key]).post(perf_url(workspace, "kpis/"), payload, format="json")
            assert response.status_code == 403
        response = session_client.post(perf_url(workspace, "kpis/"), payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["code"] == "VOLUME"
        kpi_id = response.data["id"]

        level = session_client.post(
            perf_url(workspace, f"kpis/{kpi_id}/levels/"),
            {"name": "Tier 4 - Exceptional", "min_score": "125.01", "max_score": None, "color_hex": "#16A34A"},
            format="json",
        )
        assert level.status_code == status.HTTP_201_CREATED
        reward = session_client.post(
            perf_url(workspace, f"levels/{level.data['id']}/rewards/"),
            {"reward_type": "SALARY_INCREASE", "reward_value": "10% Salary Increase"},
            format="json",
        )
        assert reward.status_code == status.HTTP_201_CREATED

        listing = client_for(members["dev"]).get(perf_url(workspace, "kpis/"))
        assert listing.status_code == 200
        assert listing.data[0]["levels"][0]["rewards"][0]["reward_value"] == "10% Salary Increase"

        duplicate = session_client.post(perf_url(workspace, "kpis/"), payload, format="json")
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestEvaluation:
    @pytest.mark.django_db
    def test_completion_creates_frozen_evaluation_and_flag(
        self, django_capture_on_commit_callbacks, session_client, workspace, project, members, states, task_count_kpi
    ):
        kpi, low, _ = task_count_kpi
        issue = make_issue(project, states["started"], [members["dev"]])
        with django_capture_on_commit_callbacks(execute=True):
            move(issue, states["completed"])

        evaluation = KPIEvaluation.objects.get(developer=members["dev"], kpi=kpi)
        assert evaluation.score == Decimal("50.00")
        assert evaluation.performance_level_id == low.id
        assert evaluation.snapshot["kpi"]["target_value"] == "2.00"

        flag = UnderperformanceFlag.objects.get(developer=members["dev"])
        assert flag.team_lead_id == members["teamlead"].id

        # Changing the KPI afterwards leaves the evaluated snapshot untouched
        session_client.patch(perf_url(workspace, f"kpis/{kpi.id}/"), {"target_value": "1"}, format="json")
        evaluation.refresh_from_db()
        assert evaluation.score == Decimal("50.00")
        assert evaluation.snapshot["kpi"]["target_value"] == "2.00"

        # A second completion appends a new snapshot; the old one stays
        second = make_issue(project, states["started"], [members["dev"]])
        with django_capture_on_commit_callbacks(execute=True):
            move(second, states["completed"])
        latest = KPIEvaluation.objects.filter(developer=members["dev"], kpi=kpi).order_by("-evaluated_at").first()
        assert latest.score == Decimal("200.00")
        assert latest.rewards[0]["reward_value"] == "5% Salary Increase"
        assert KPIEvaluation.objects.filter(developer=members["dev"]).count() == 2
        # Only one open flag per developer and KPI
        assert UnderperformanceFlag.objects.filter(developer=members["dev"]).count() == 1

    @pytest.mark.django_db
    def test_efficiency_uses_effective_time(
        self, django_capture_on_commit_callbacks, session_client, workspace, project, members, states
    ):
        kpi = KPIDefinition.objects.create(
            workspace=workspace,
            name="Speed",
            code="SPEED",
            metric_type="TASK_TIME_EFFICIENCY",
            target_value=Decimal("10"),
        )
        issue = make_issue(project, states["started"], [members["dev"]])
        IssueTimeTracking.objects.filter(issue=issue).update(automatic_duration_seconds=12 * 3600, auto_start_time=None)
        IssueTimeTracking.objects.filter(issue=issue).update(is_timer_running=False)
        with django_capture_on_commit_callbacks(execute=True):
            issue = move(issue, states["completed"])
        assert KPIEvaluation.objects.get(kpi=kpi).score == Decimal("83.33")

        with django_capture_on_commit_callbacks(execute=True):
            session_client.patch(
                project_url(workspace, project, f"issues/{issue.id}/time-tracking/"),
                {"manual_duration_seconds": 8 * 3600},
                format="json",
            )
        latest = KPIEvaluation.objects.filter(kpi=kpi).order_by("-evaluated_at").first()
        assert latest.score == Decimal("125.00")


@pytest.mark.contract
class TestPointRules:
    @pytest.mark.django_db
    def test_only_admins_manage_rules(self, session_client, workspace, members):
        payload = {"name": "Urgent closer", "trigger_event": "HIGH_PRIORITY_TASK_CLOSED", "points_delta": 30}
        response = client_for(members["lead"]).post(perf_url(workspace, "point-rules/"), payload, format="json")
        assert response.status_code == 403
        assert session_client.post(perf_url(workspace, "point-rules/"), payload, format="json").status_code == 201
        bad = {"name": "Penalty", "trigger_event": "REGRESSION_BUG_LOGGED", "points_delta": 20}
        assert session_client.post(perf_url(workspace, "point-rules/"), bad, format="json").status_code == 400

    @pytest.mark.django_db
    def test_high_priority_and_early_completion_award_once(
        self, django_capture_on_commit_callbacks, workspace, project, members, states
    ):
        DeveloperPointRule.objects.create(
            workspace=workspace,
            name="Urgent",
            trigger_event="HIGH_PRIORITY_TASK_CLOSED",
            points_delta=30,
            multiplier=Decimal("1.5"),
        )
        DeveloperPointRule.objects.create(
            workspace=workspace, name="Early", trigger_event="TASK_COMPLETED_EARLY", points_delta=50, threshold=20
        )
        issue = make_issue(project, states["started"], [members["dev"]], priority="urgent")
        IssueTimeTracking.objects.filter(issue=issue).update(
            automatic_duration_seconds=3600, target_duration_seconds=3 * 3600, is_timer_running=False
        )
        with django_capture_on_commit_callbacks(execute=True):
            issue = move(issue, states["completed"])
        with django_capture_on_commit_callbacks(execute=True):
            issue = move(issue, states["started"])
        with django_capture_on_commit_callbacks(execute=True):
            move(issue, states["completed"])

        ledger = DeveloperPointLedger.objects.filter(developer=members["dev"])
        assert sorted(ledger.values_list("points_awarded", flat=True)) == [45, 50]

    @pytest.mark.django_db
    def test_regression_bug_penalises_completed_work(
        self, django_capture_on_commit_callbacks, workspace, project, members, states
    ):
        DeveloperPointRule.objects.create(
            workspace=workspace, name="Regression", trigger_event="REGRESSION_BUG_LOGGED", points_delta=-20
        )
        delivered = make_issue(project, states["completed"], [members["dev"]])
        label = Label.objects.create(workspace=workspace, project=project, name="Bug")
        with django_capture_on_commit_callbacks(execute=True):
            bug = make_issue(project, states["backlog"], [members["dev2"]], parent=delivered)
            IssueLabel.objects.create(issue=bug, label=label, project=project)
            bug.save()
        entry = DeveloperPointLedger.objects.get(trigger_event="REGRESSION_BUG_LOGGED")
        assert entry.developer_id == members["dev"].id
        assert entry.points_awarded == -20

    @pytest.mark.django_db
    def test_on_time_streak(self, django_capture_on_commit_callbacks, workspace, project, members, states):
        DeveloperPointRule.objects.create(
            workspace=workspace, name="Streak", trigger_event="ON_TIME_DELIVERY_STREAK", points_delta=75, threshold=2
        )
        due = timezone.now().date() + timedelta(days=3)
        for _ in range(2):
            issue = make_issue(project, states["started"], [members["dev"]], target_date=due)
            with django_capture_on_commit_callbacks(execute=True):
                move(issue, states["completed"])
        assert DeveloperPointLedger.objects.filter(trigger_event="ON_TIME_DELIVERY_STREAK").count() == 1


@pytest.mark.contract
class TestCodeReviews:
    @pytest.mark.django_db
    def test_leads_log_reviews_and_reviewers_earn_points(self, workspace, project, members, states):
        DeveloperPointRule.objects.create(
            workspace=workspace, name="Reviews", trigger_event="CODE_REVIEW_APPROVED", points_delta=15
        )
        issue = make_issue(project, states["started"], [members["dev"]])
        url = project_url(workspace, project, "code-reviews/")
        payload = {
            "issue": str(issue.id),
            "reviewer": str(members["dev2"].id),
            "approval_status": "approved",
            "comments_count": 4,
            "review_duration_seconds": 1800,
        }
        assert client_for(members["dev"]).post(url, payload, format="json").status_code == 403
        assert client_for(members["dev"]).get(url).status_code == 403
        response = client_for(members["teamlead"]).post(url, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert CodeReviewLog.objects.get().lead_or_director_id == members["teamlead"].id
        assert DeveloperPointLedger.objects.get(developer=members["dev2"]).points_awarded == 15

        summary = client_for(members["lead"]).get(url).data["summary"]
        assert summary["total"] == 1
        assert summary["approval_rate"] == 100.0

        outsider = make_user("outsider")
        payload["reviewer"] = str(outsider.id)
        assert client_for(members["teamlead"]).post(url, payload, format="json").status_code == 400


@pytest.mark.contract
class TestSpotlight:
    @pytest.mark.django_db
    def test_employee_of_the_month_and_leaderboard(
        self, django_capture_on_commit_callbacks, session_client, workspace, project, members, states, task_count_kpi
    ):
        for user, count in ((members["dev"], 3), (members["dev2"], 1)):
            for _ in range(count):
                issue = make_issue(project, states["started"], [user])
                with django_capture_on_commit_callbacks(execute=True):
                    move(issue, states["completed"])

        response = client_for(members["dev"]).get(perf_url(workspace, "employee-of-the-month/"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["is_provisional"] is True
        assert response.data["employee_of_the_month"]["developer"]["id"] == str(members["dev"].id)
        assert response.data["employee_of_the_month"]["completed_count"] == 3
        assert response.data["employee_of_the_month"]["rewards"][0]["reward_value"] == "5% Salary Increase"
        assert [row["rank"] for row in response.data["leaderboard"]] == [1, 2]
        assert response.data["open_flag_count"] is None

        # Both developers dipped into the underperformance tier at some point this month
        assert session_client.get(perf_url(workspace, "employee-of-the-month/")).data["open_flag_count"] == 2

    @pytest.mark.django_db
    def test_award_images_and_settings_are_admin_only(self, session_client, workspace, members):
        payload = {"title": "Golden trophy", "image_url": "https://example.com/trophy.png"}
        response = client_for(members["dev"]).post(perf_url(workspace, "award-images/"), payload, format="json")
        assert response.status_code == 403
        response = session_client.post(perf_url(workspace, "award-images/"), payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["award_image"]["display_url"] == "https://example.com/trophy.png"

        settings_url = perf_url(workspace, "settings/")
        denied = client_for(members["dev"]).patch(settings_url, {"leaderboard_size": 10}, format="json")
        assert denied.status_code == 403
        assert session_client.patch(settings_url, {"leaderboard_size": 7}, format="json").status_code == 400
        response = session_client.patch(
            perf_url(workspace, "settings/"), {"leaderboard_size": 10, "award_display_count": 6}, format="json"
        )
        assert response.status_code == 200
        assert response.data["award_display_count"] == 6

    @pytest.mark.django_db
    def test_outsiders_are_refused(self, workspace):
        outsider = make_user("stranger")
        assert client_for(outsider).get(perf_url(workspace, "employee-of-the-month/")).status_code == 403
        assert client_for(outsider).get(perf_url(workspace, "kpis/")).status_code == 403


@pytest.mark.contract
class TestCodeReviewAccess:
    """The app shows the code review log only where it can be used: leads, team leads and admins."""

    @pytest.mark.django_db
    def test_leads_see_their_projects_and_members_none(self, workspace, project, members, create_user):
        def access(user):
            return client_for(user).get(perf_url(workspace, "code-review-access/")).json()

        assert access(create_user) == {"all_projects": True, "project_ids": []}
        for key in ("lead", "teamlead"):
            assert access(members[key]) == {"all_projects": False, "project_ids": [str(project.id)]}
        for key in ("dev", "guest"):
            assert access(members[key])["project_ids"] == []
            # and the log itself still refuses them
            assert client_for(members[key]).get(project_url(workspace, project, "code-reviews/")).status_code == 403

    @pytest.mark.django_db
    def test_outsiders_are_refused(self, workspace, project):
        outsider = make_user("outsider")
        assert client_for(outsider).get(perf_url(workspace, "code-review-access/")).status_code == 403


@pytest.mark.contract
class TestMyTeamspaces:
    @pytest.mark.django_db
    def test_people_see_the_teamspaces_they_belong_to_and_their_part(self, workspace, project, members):
        def mine(user):
            (only,) = client_for(user).get("/api/users/me/teamspaces/").json()["workspaces"]
            return {team["name"]: team for team in only["teamspaces"]}

        dev_teams = mine(members["dev"])
        assert dev_teams["Core"]["your_roles"] == ["member"]
        assert [lead["id"] for lead in dev_teams["Core"]["leads"]] == [str(members["teamlead"].id)]
        assert dev_teams["Core"]["project"]["identifier"] == "PRF"
        assert mine(members["teamlead"])["Core"]["your_roles"] == ["lead"]
        assert mine(members["dev2"]) == {}

    @pytest.mark.django_db
    def test_it_lists_only_your_own(self, workspace, project, members):
        other = make_user("other")
        assert client_for(other).get("/api/users/me/teamspaces/").json() == {"workspaces": []}
