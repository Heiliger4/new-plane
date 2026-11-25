"""Contract tests for the Engineering KPI framework (docs/features/kpi-features)."""

from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    GlobalTeam,
    Issue,
    IssueAssignee,
    EstimatePoint,
    KPICalculationRun,
    KPIMemberRating,
    KPIScoreSnapshot,
    KPITemplateVersion,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    WorkspaceMember,
)
from plane.utils.kpi_framework import lock as lock_module
from plane.utils.kpi_framework.engine import calculate_workspace
from plane.utils.kpi_framework.runner import start_run
from plane.utils.permissions.access import ensure_roles


class FakeRedis:
    """Just enough of redis for the calculation lock."""

    def __init__(self):
        self.store = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.store:
            return None
        self.store[key] = value.encode() if isinstance(value, str) else value
        return True

    def get(self, key):
        return self.store.get(key)

    def eval(self, script, numkeys, key, value):
        if self.store.get(key) == (value.encode() if isinstance(value, str) else value):
            del self.store[key]
            return 1
        return 0


@pytest.fixture(autouse=True)
def isolated_services(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(lock_module, "redis_instance", lambda: fake)
    monkeypatch.setenv("KPI_DATA_SOURCE_MODE", "mock")
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.kpi_framework.workspace.run_kpi_calculation.delay") as delay,
    ):
        yield {"redis": fake, "delay": delay}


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
    project = Project.objects.create(
        name="KPI Project", identifier="KPI", workspace=workspace, created_by=create_user, teamspace_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def people(db, workspace, project):
    """
    A lead, two engineers, two directors (workspace admins with the Director role, not in the project)
    and an unrelated member.
    """
    director_role = next(role for role in ensure_roles(workspace.id) if role.key == "director")
    result = {}
    for key, in_project in [
        ("lead", True),
        ("dev1", True),
        ("dev2", True),
        ("director", False),
        ("director2", False),
        ("other", True),
    ]:
        user = make_user(key)
        WorkspaceMember.objects.create(
            workspace=workspace,
            member=user,
            # Director is an Admin-based role
            role=20 if key.startswith("director") else 15,
            custom_role=director_role if key.startswith("director") else None,
        )
        if in_project:
            ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
        result[key] = user
    return result


@pytest.fixture
def global_team(db, workspace, people):
    # directors are set on the global teamspace, for every project
    global_team = GlobalTeam.objects.create(workspace=workspace, name="Core API")
    global_team.directors.add(people["director"])
    return global_team


@pytest.fixture
def team(db, project, people, create_user, global_team):
    # starts with the global teamspace's director
    team = ProjectTeam.objects.create(
        project=project, global_team=global_team, name="Core API", lead=people["lead"], created_by=create_user
    )
    for key in ("lead", "dev1", "dev2"):
        ProjectTeamMember.objects.create(team=team, member=people[key], project=project)
    return team


@pytest.fixture
def completed_state(db, project):
    return State.objects.create(name="Done", project=project, workspace=project.workspace, group="completed")


def kpi_url(workspace, path):
    return f"/api/workspaces/{workspace.slug}/kpi/{path}"


def ratings_url(workspace, project, team):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/teams/{team.id}/kpi/ratings/"


@pytest.mark.contract
class TestTemplates:
    @pytest.mark.django_db
    def test_registry_is_listed_with_an_initial_active_version(self, session_client, workspace):
        response = session_client.get(kpi_url(workspace, "templates/"))
        assert response.status_code == status.HTTP_200_OK
        templates = {item["key"]: item for item in response.data["templates"]}
        assert {"development", "qa", "product_owner", "devops"} <= set(templates)
        # only the development template is configured; the others are catalog placeholders
        assert templates["qa"]["is_configured"] is False and templates["qa"]["versions"] == []
        development = templates["development"]
        assert development["is_system"] is True
        assert [version["status"] for version in development["versions"]] == ["active"]
        assert development["versions"][0]["total_weight"] == 100

    @pytest.mark.django_db
    def test_editing_the_active_version_branches_a_draft(self, session_client, workspace):
        data = session_client.get(kpi_url(workspace, "templates/")).data
        active = next(t for t in data["templates"] if t["key"] == "development")["versions"][0]
        url = kpi_url(workspace, f"templates/development/versions/{active['id']}/")

        response = session_client.patch(url, {"schedule_rules": {"day_cost_rate": 3}}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["branched"] is True
        draft = response.data["version"]
        assert draft["status"] == "draft" and draft["version"] == "v1.1"
        assert draft["schedule_rules"]["day_cost_rate"] == 3
        # The active version itself is untouched
        assert KPITemplateVersion.objects.get(pk=active["id"]).schedule_rules["day_cost_rate"] == 2

        # Editing the draft happens in place
        draft_url = kpi_url(workspace, f"templates/development/versions/{draft['id']}/")
        response = session_client.patch(draft_url, {"dimensions": [{"key": "delivery", "weight": 30}]}, format="json")
        assert response.status_code == status.HTTP_200_OK and response.data["branched"] is False
        # raising one weight takes the difference equally from the others, so the total stays 100%
        weights = {item["key"]: item["weight"] for item in response.data["version"]["dimensions"]}
        assert weights["delivery"] == 30
        assert response.data["version"]["total_weight"] == 100

    @pytest.mark.django_db
    def test_enforce_requires_exactly_100_and_archives_the_previous(self, session_client, workspace):
        data = session_client.get(kpi_url(workspace, "templates/")).data
        active = next(t for t in data["templates"] if t["key"] == "development")["versions"][0]
        draft = session_client.patch(
            kpi_url(workspace, f"templates/development/versions/{active['id']}/"),
            {"dimensions": [{"key": "delivery", "weight": 10}]},
            format="json",
        ).data["version"]
        enforce_url = kpi_url(workspace, f"templates/development/versions/{draft['id']}/")

        # lowering one weight hands the difference to the others, so the draft is still at 100%
        assert draft["total_weight"] == 100
        response = session_client.post(enforce_url, {}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["status"] == "active"
        assert KPITemplateVersion.objects.get(pk=active["id"]).status == "historical"

    @pytest.mark.django_db
    def test_enforced_versions_cannot_be_discarded(self, session_client, workspace):
        data = session_client.get(kpi_url(workspace, "templates/")).data
        active = next(t for t in data["templates"] if t["key"] == "development")["versions"][0]
        response = session_client.delete(kpi_url(workspace, f"templates/development/versions/{active['id']}/"))
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_members_cannot_change_templates(self, workspace, people):
        client = client_for(people["dev1"])
        data = client.get(kpi_url(workspace, "templates/")).data
        active = next(t for t in data["templates"] if t["key"] == "development")["versions"][0]
        response = client.patch(
            kpi_url(workspace, f"templates/development/versions/{active['id']}/"), {"notes": "x"}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
class TestTeamspaceSettings:
    @pytest.mark.django_db
    def test_admin_selects_template_but_not_the_director(self, session_client, workspace, project, team, people):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/teams/{team.id}/"
        director_ids = sorted(str(user_id) for user_id in team.directors.values_list("id", flat=True))
        response = session_client.patch(
            url, {"kpi_template_key": "development", "director_ids": [str(people["director2"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["kpi_template_key"] == "development"
        # directors are only assigned in Settings, Directors
        assert response.data["director_ids"] == director_ids

    @pytest.mark.django_db
    def test_unknown_and_placeholder_templates_are_rejected(self, session_client, workspace, project, team):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/teams/{team.id}/"
        for key in ("nope", "qa"):
            response = session_client.patch(url, {"kpi_template_key": key}, format="json")
            assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_new_teamspaces_default_to_the_development_template(self, session_client, workspace, project):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/teams/"
        platform = GlobalTeam.objects.create(workspace=workspace, name="Platform")
        response = session_client.post(url, {"global_team_id": str(platform.id)}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["kpi_template_key"] == "development"


@pytest.mark.contract
class TestRatings:
    @pytest.mark.django_db
    def test_lead_rates_members_but_not_themselves(self, workspace, project, team, people):
        client = client_for(people["lead"])
        panel = client.get(ratings_url(workspace, project, team)).data
        assert panel["evaluator_role"] == "lead"
        rateable = {item["member_id"] for item in panel["members"] if item["can_rate"]}
        assert rateable == {str(people["dev1"].id), str(people["dev2"].id)}
        assert {item["key"] for item in panel["rating_dimensions"]} == {"engineering_quality", "collaboration"}

        response = client.post(
            ratings_url(workspace, project, team),
            {"ratings": [{"member_id": str(people["dev1"].id), "dimension_key": "collaboration", "score": 100}]},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert KPIMemberRating.objects.get(ratee=people["dev1"]).score == 100

        response = client.post(
            ratings_url(workspace, project, team),
            {"ratings": [{"member_id": str(people["lead"].id), "dimension_key": "collaboration", "score": 100}]},
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_director_rates_only_the_lead(self, workspace, project, team, people):
        client = client_for(people["director"])
        panel = client.get(ratings_url(workspace, project, team)).data
        assert panel["evaluator_role"] == "director"
        assert [item["member_id"] for item in panel["members"] if item["can_rate"]] == [str(people["lead"].id)]

        response = client.post(
            ratings_url(workspace, project, team),
            {"ratings": [{"member_id": str(people["dev1"].id), "dimension_key": "engineering_quality", "score": 80}]},
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_members_cannot_rate_and_see_only_their_own_ratings(self, workspace, project, team, people):
        client = client_for(people["dev1"])
        panel = client.get(ratings_url(workspace, project, team)).data
        assert [item["member_id"] for item in panel["members"]] == [str(people["dev1"].id)]
        response = client.post(
            ratings_url(workspace, project, team),
            {"ratings": [{"member_id": str(people["dev2"].id), "dimension_key": "collaboration", "score": 80}]},
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_scores_are_any_percentage_from_0_to_100(self, workspace, project, team, people):
        client = client_for(people["lead"])
        for score, expected in ((75, 201), (0, 201), (100, 201), (101, 400), (-1, 400), ("80", 400), (79.5, 400)):
            # the first rating in a cycle stands, so each valid score is tried as a fresh first rating
            if expected == 201:
                KPIMemberRating.objects.filter(ratee=people["dev1"]).delete()
            response = client.post(
                ratings_url(workspace, project, team),
                {"ratings": [{"member_id": str(people["dev1"].id), "dimension_key": "collaboration", "score": score}]},
                format="json",
            )
            assert response.status_code == expected, score
        assert KPIMemberRating.objects.filter(ratee=people["dev1"]).order_by("-rated_at").first().score == 100


def complete(issue, day):
    Issue.objects.filter(pk=issue.pk).update(
        completed_at=datetime(day.year, day.month, day.day, 12, tzinfo=dt_timezone.utc)
    )


@pytest.mark.contract
class TestCalculation:
    @pytest.mark.django_db
    def test_scores_members_per_teamspace_and_keeps_the_best(
        self, session_client, workspace, project, team, people, completed_state, create_user
    ):
        today = timezone.now().date()
        period_day = today.replace(day=1)
        # dev1 finished a Large item on time in this teamspace
        issue = Issue.objects.create(
            name="Wallet", project=project, state=completed_state, start_date=period_day, target_date=period_day
        )
        IssueAssignee.objects.create(issue=issue, assignee=people["dev1"], project=project)
        complete(issue, period_day)
        # XL on the default scale is worth 8 KPI points
        Issue.objects.filter(pk=issue.pk).update(
            estimate_point=EstimatePoint.objects.get(
                estimate__project=project, estimate__is_workspace_scale=True, key=5
            )
        )
        # dev1 is also in a second teamspace with nothing completed
        second = ProjectTeam.objects.create(project=project, name="Second")
        ProjectTeamMember.objects.create(team=second, member=people["dev1"], project=project)

        run, payload = start_run(workspace.id, "manual", period_day, user=create_user)
        calculate_workspace(run)
        lock_module.release_lock(workspace.id, payload)

        dev1 = KPIScoreSnapshot.objects.filter(run=run, member=people["dev1"])
        assert dev1.count() == 2
        # Each teamspace is scored independently with its own template; the higher score ranks
        best = dev1.get(is_best=True)
        assert best.overall_score == max(snapshot.overall_score for snapshot in dev1)
        core = dev1.get(team=team)
        assert core.template_key == "development"
        # both teamspaces are in the same project, so both see the same work item
        assert dev1.get(team=second).lifecycle["completed_count"] == 1
        delivery = next(item for item in core.dimensions if item["key"] == "delivery")
        assert delivery["score"] == "100.00"
        assert core.lifecycle["difficulty_points"] == 8

        response = session_client.get(kpi_url(workspace, f"leaderboard/?month={period_day:%Y-%m}"))
        assert response.status_code == status.HTTP_200_OK
        member_ids = [row["member_id"] for row in response.data["rows"]]
        assert member_ids.count(str(people["dev1"].id)) == 1
        assert response.data["rows"][0]["rank"] == 1

    @pytest.mark.django_db
    def test_unestimated_work_counts_as_the_easiest_level(
        self, workspace, project, team, people, completed_state, create_user
    ):
        period_day = timezone.now().date().replace(day=1)
        issue = Issue.objects.create(
            name="No estimate", project=project, state=completed_state, start_date=period_day, target_date=period_day
        )
        IssueAssignee.objects.create(issue=issue, assignee=people["dev1"], project=project)
        complete(issue, period_day)

        run, payload = start_run(workspace.id, "manual", period_day, user=create_user)
        calculate_workspace(run)
        lock_module.release_lock(workspace.id, payload)

        snapshot = KPIScoreSnapshot.objects.get(run=run, member=people["dev1"], team=team)
        item = snapshot.lifecycle["work_items"][0]
        assert item["estimate_assigned"] is False and item["estimate_name"] == "XS"
        assert snapshot.lifecycle["difficulty_points"] == 1 and snapshot.lifecycle["unestimated_count"] == 1
        assert any("no estimate" in warning for warning in snapshot.warnings)

    @pytest.mark.django_db
    def test_employee_of_the_month_is_picked_per_global_team(
        self, session_client, workspace, project, team, people, completed_state, create_user
    ):
        today = timezone.now().date()
        period_day = today.replace(day=1)
        backend = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        business = GlobalTeam.objects.create(workspace=workspace, name="Business")
        empty = GlobalTeam.objects.create(workspace=workspace, name="DBA")
        ProjectTeam.objects.filter(pk=team.pk).update(global_team=backend)
        sales = ProjectTeam.objects.create(project=project, name="Business", global_team=business, lead=people["other"])
        ProjectTeamMember.objects.create(team=sales, member=people["other"], project=project)
        # dev1 does strong work in Backend; "other" is alone in Business
        issue = Issue.objects.create(
            name="Wallet", project=project, state=completed_state, start_date=period_day, target_date=period_day
        )
        IssueAssignee.objects.create(issue=issue, assignee=people["dev1"], project=project)
        complete(issue, period_day)

        run, payload = start_run(workspace.id, "manual", period_day, user=create_user)
        calculate_workspace(run)
        lock_module.release_lock(workspace.id, payload)

        response = session_client.get(kpi_url(workspace, f"employee-of-the-month/?month={period_day:%Y-%m}"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["is_provisional"] is True
        winners = {item["global_team"]["name"]: item for item in response.data["results"]}
        best_backend = (
            KPIScoreSnapshot.objects.filter(run=run, team=team).order_by("-overall_score", "created_at").first()
        )
        assert winners["Backend"]["winner"]["member_id"] == str(best_backend.member_id)
        # Business is ranked on its own: its only person wins there, not the Backend leader
        assert winners["Business"]["winner"]["member_id"] == str(people["other"].id)
        assert winners["Business"]["ranked"] == 1
        assert winners["DBA"]["winner"] is None and str(empty.id) == winners["DBA"]["global_team"]["id"]
        # each team's live top list for the month
        assert [row["member_id"] for row in winners["Business"]["leaders"]] == [str(people["other"].id)]
        assert winners["Backend"]["leaders"][0]["member_id"] == str(best_backend.member_id)
        assert winners["DBA"]["leaders"] == []

        # scores are shared with everyone in the workspace: a member sees the winners with their scores
        client = client_for(people["dev2"])
        data = client.get(kpi_url(workspace, f"employee-of-the-month/?month={period_day:%Y-%m}")).data
        other_winner = next(item for item in data["results"] if item["global_team"]["name"] == "Business")["winner"]
        assert other_winner["member_id"] == str(people["other"].id) and other_winner["score"] is not None

        # the leaderboard can be narrowed to one global team
        rows = session_client.get(
            kpi_url(workspace, f"leaderboard/?month={period_day:%Y-%m}&global_team_id={business.id}")
        ).data["rows"]
        assert [row["member_id"] for row in rows] == [str(people["other"].id)]

    @pytest.mark.django_db
    def test_the_award_moves_to_the_month_that_just_ended(
        self, session_client, workspace, project, team, people, completed_state, create_user
    ):
        """Once a month is over its winners are the Employee of the Month and the race is for the new month: on the
        1st of the next month this month's scores are the award, and the live race is the next month's."""
        this_month = timezone.now().date().replace(day=1)
        next_month = (this_month + timedelta(days=32)).replace(day=1)
        backend = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        ProjectTeam.objects.filter(pk=team.pk).update(global_team=backend)
        issue = Issue.objects.create(
            name="Wallet", project=project, state=completed_state, start_date=this_month, target_date=this_month
        )
        IssueAssignee.objects.create(issue=issue, assignee=people["dev1"], project=project)
        complete(issue, this_month)
        run, payload = start_run(workspace.id, "manual", this_month, user=create_user)
        calculate_workspace(run)
        lock_module.release_lock(workspace.id, payload)

        # while the month runs, its leader is provisional and the race is this month
        with mock.patch("plane.app.views.kpi_framework.workspace.timezone.localdate", return_value=this_month):
            running = session_client.get(kpi_url(workspace, "employee-of-the-month/")).data
        assert running["is_provisional"] is True and running["month"] == this_month.isoformat()

        # the day after it ends: this month is the award, final, and the race is for the next month
        with mock.patch("plane.app.views.kpi_framework.workspace.timezone.localdate", return_value=next_month):
            ended = session_client.get(kpi_url(workspace, "employee-of-the-month/")).data
        assert ended["period_start"] == this_month.isoformat() and ended["is_provisional"] is False
        assert ended["month"] == next_month.isoformat()
        winners = {item["global_team"]["name"]: item for item in ended["results"]}
        assert winners["Backend"]["winner"]["member_id"] == str(people["dev1"].id)
        # nobody is scored for the new month yet
        assert winners["Backend"]["leaders"] == []

    @pytest.mark.django_db
    def test_manual_trigger_is_refused_while_locked(self, session_client, workspace, isolated_services):
        lock_module.acquire_lock(workspace.id, "scheduled")
        response = session_client.post(kpi_url(workspace, "calculation/"), {}, format="json")
        assert response.status_code == status.HTTP_409_CONFLICT
        assert "scheduled job" in response.data["error"]
        isolated_services["delay"].assert_not_called()

    @pytest.mark.django_db
    def test_manual_trigger_queues_a_run(self, session_client, workspace, isolated_services):
        response = session_client.post(kpi_url(workspace, "calculation/"), {}, format="json")
        assert response.status_code == status.HTTP_202_ACCEPTED
        assert KPICalculationRun.objects.get(pk=response.data["id"]).status == "running"
        isolated_services["delay"].assert_called_once()

    @pytest.mark.django_db
    def test_members_cannot_recalculate_but_see_everyones_scores(self, workspace, people, team):
        client = client_for(people["dev1"])
        assert client.post(kpi_url(workspace, "calculation/"), {}, format="json").status_code == 403
        response = client.get(kpi_url(workspace, f"members/{people['dev2'].id}/scorecard/"))
        assert response.status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_members_of_a_teamspace_are_scored_grouped_and_averaged_per_teamspace(
        self, session_client, workspace, project, team, people, completed_state, create_user
    ):
        from plane.db.models import GlobalTeamMember, User, WorkspaceMember

        today = timezone.now().date()
        period_day = today.replace(day=1)
        backend = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        ProjectTeam.objects.filter(pk=team.pk).update(global_team=backend)
        frontend = GlobalTeam.objects.create(workspace=workspace, name="Frontend")

        def member(name, role=15, team=None):
            user = User.objects.create(email=f"{name}@example.com", username=name)
            WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
            if team:
                GlobalTeamMember.objects.create(workspace=workspace, team=team, member=user)
            issue = Issue.objects.create(
                name=f"Work of {name}",
                project=project,
                state=completed_state,
                start_date=period_day,
                target_date=period_day,
            )
            IssueAssignee.objects.create(issue=issue, assignee=user, project=project)
            complete(issue, period_day)
            return user

        # in the Frontend workspace teamspace but in none of its project teamspaces: scored across all their work
        kidus = member("kidus", team=frontend)
        loner = member("loner")  # in no teamspace: not scored
        boss = member("boss", role=20, team=frontend)  # admins (the C-Suite too) are not scored
        guest = member("visitor", role=5, team=frontend)  # nor guests

        run, payload = start_run(workspace.id, "manual", period_day, user=create_user)
        calculate_workspace(run)
        lock_module.release_lock(workspace.id, payload)

        snapshot = KPIScoreSnapshot.objects.get(run=run, member=kidus)
        assert snapshot.team is None and snapshot.global_team_id == frontend.id
        assert snapshot.lifecycle["completed_count"] == 1
        for left_out in (loner, boss, guest, create_user):
            assert not KPIScoreSnapshot.objects.filter(run=run, member=left_out).exists()

        data = client_for(people["dev1"]).get(kpi_url(workspace, f"leaderboard/?month={period_day:%Y-%m}")).data
        groups = {row["member_id"]: row["global_team_name"] for row in data["rows"]}
        assert groups[str(kidus.id)] == "Frontend"
        # a teamspace's score is the sum of its members' scores divided by how many there are
        scores = {item["name"]: item for item in data["teamspace_scores"]}
        backend_best = {}
        for row in KPIScoreSnapshot.objects.filter(run=run, team=team).values("member_id", "overall_score"):
            backend_best[row["member_id"]] = max(backend_best.get(row["member_id"], 0), row["overall_score"])
        expected = round(sum(backend_best.values()) / len(backend_best), 2)
        assert float(scores["Backend"]["score"]) == float(expected)
        assert scores["Backend"]["members"] == len(backend_best)
        assert scores["Frontend"]["members"] == 1

    @pytest.mark.django_db
    def test_scheduled_run_skips_when_locked(self, workspace, team):
        from plane.bgtasks.kpi_framework_task import scheduled_kpi_calculation

        lock_module.acquire_lock(workspace.id, "manual")
        scheduled_kpi_calculation()
        assert not KPICalculationRun.objects.filter(workspace=workspace).exists()

    @pytest.mark.django_db
    def test_future_month_is_refused(self, session_client, workspace):
        future = date.today() + timedelta(days=62)
        response = session_client.post(kpi_url(workspace, "calculation/"), {"month": f"{future:%Y-%m}"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestWorkspaceCatalog:
    @pytest.mark.django_db
    def test_custom_template_lifecycle(self, session_client, workspace, project, team):
        response = session_client.post(
            kpi_url(workspace, "custom-templates/"),
            {"name": "Data Team KPI", "description": "Analysts", "base_template_key": "development"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["key"] == "data_team_kpi" and response.data["is_custom"] is True
        placeholder_base = session_client.post(
            kpi_url(workspace, "custom-templates/"), {"name": "X", "base_template_key": "qa"}, format="json"
        )
        assert placeholder_base.status_code == status.HTTP_400_BAD_REQUEST
        version = response.data["versions"][0]
        assert version["status"] == "active" and version["total_weight"] == 100

        # a custom dimension can be added to a draft and a teamspace can use the template
        draft = session_client.patch(
            kpi_url(workspace, f"templates/data_team_kpi/versions/{version['id']}/"),
            {"add_dimension": {"label": "Communication", "formula": "lead_rating", "weight": 10}},
            format="json",
        ).data["version"]
        assert any(item["key"] == "communication" for item in draft["dimensions"])
        # the template is set on the global teamspace, which the project teamspace follows
        team_url = f"/api/workspaces/{workspace.slug}/global-teams/{team.global_team_id}/"
        assert session_client.patch(team_url, {"kpi_template_key": "data_team_kpi"}, format="json").status_code == 200

        # in use, so it cannot be deleted; built-in templates never can
        delete_url = kpi_url(workspace, "custom-templates/data_team_kpi/")
        assert session_client.delete(delete_url).status_code == status.HTTP_400_BAD_REQUEST
        assert session_client.delete(kpi_url(workspace, "custom-templates/development/")).status_code == 400
        session_client.patch(team_url, {"kpi_template_key": "development"}, format="json")
        assert session_client.delete(delete_url).status_code == status.HTTP_204_NO_CONTENT
        assert not KPITemplateVersion.objects.filter(workspace=workspace, template_key="data_team_kpi").exists()

    @pytest.mark.django_db
    def test_custom_rating_dimension_appears_in_the_rating_panel(
        self, session_client, workspace, project, team, people
    ):
        data = session_client.get(kpi_url(workspace, "templates/")).data
        active = next(t for t in data["templates"] if t["key"] == "development")["versions"][0]
        base = kpi_url(workspace, "templates/development/versions/")
        draft = session_client.patch(
            f"{base}{active['id']}/",
            {"add_dimension": {"label": "Communication", "formula": "lead_rating", "weight": 10}},
            format="json",
        ).data["version"]
        session_client.patch(f"{base}{draft['id']}/", {"auto_balance": True}, format="json")
        assert session_client.post(f"{base}{draft['id']}/", {}, format="json").status_code == 200

        panel = client_for(people["lead"]).get(ratings_url(workspace, project, team)).data
        assert "communication" in [item["key"] for item in panel["rating_dimensions"]]


def directors_of(team):
    return {str(user_id) for user_id in team.directors.values_list("id", flat=True)}


@pytest.mark.contract
class TestDirectors:
    @pytest.mark.django_db
    def test_admin_lists_and_assigns_directors(
        self, session_client, workspace, project, team, people, global_team, create_user
    ):
        assert directors_of(team) == {str(people["director"].id)}
        # a second project using the same global teamspace starts with its directors
        other_project = Project.objects.create(
            name="Second", identifier="SEC", workspace=workspace, created_by=create_user, teamspace_view=True
        )
        other = ProjectTeam.objects.create(project=other_project, global_team=global_team, name="Core API")
        assert directors_of(other) == {str(people["director"].id)}

        url = kpi_url(workspace, "directors/")
        response = session_client.get(url)
        assert response.status_code == status.HTTP_200_OK and response.data["can_assign"] is True
        assert {str(people["director"].id), str(people["director2"].id)} <= set(response.data["eligible_director_ids"])
        assert str(people["other"].id) not in response.data["eligible_director_ids"]
        row = next(item for item in response.data["teams"] if item["id"] == str(global_team.id))
        assert row["director_ids"] == [str(people["director"].id)]
        assert {item["team_id"] for item in row["projects"]} == {str(team.id), str(other.id)}

        # several directors for the global teamspace, in every project
        both = sorted([str(people["director"].id), str(people["director2"].id)])
        response = session_client.patch(f"{url}{global_team.id}/", {"director_ids": both}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["director_ids"] == both
        for item in (global_team, team, other):
            assert directors_of(item) == set(both)

        # only people whose role rates team leads
        response = session_client.patch(
            f"{url}{global_team.id}/", {"director_ids": [*both, str(people["other"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert directors_of(global_team) == set(both)

        assert session_client.patch(f"{url}{global_team.id}/", {"director_ids": []}, format="json").status_code == 200
        for item in (global_team, team, other):
            assert directors_of(item) == set()

    @pytest.mark.django_db
    def test_someone_moved_off_the_director_role_stops_directing(
        self, session_client, workspace, team, people, global_team
    ):
        url = kpi_url(workspace, f"directors/{global_team.id}/")
        both = sorted([str(people["director"].id), str(people["director2"].id)])
        assert session_client.patch(url, {"director_ids": both}, format="json").status_code == 200
        # made a Member in Settings, Members: they can no longer rate leads, so they leave every teamspace
        member = WorkspaceMember.objects.get(workspace=workspace, member=people["director2"])
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/members/{member.id}/", {"role": 15}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        for item in (global_team, team):
            assert directors_of(item) == {str(people["director"].id)}

    @pytest.mark.django_db
    def test_the_single_director_form_is_still_understood(self, session_client, workspace, people, global_team):
        url = kpi_url(workspace, f"directors/{global_team.id}/")
        response = session_client.patch(url, {"director_id": str(people["director2"].id)}, format="json")
        assert response.status_code == 200 and response.data["director_ids"] == [str(people["director2"].id)]
        assert session_client.patch(url, {"director_id": None}, format="json").data["director_ids"] == []

    @pytest.mark.django_db
    def test_directors_are_admins_and_manage_every_teamspace(self, workspace, team, people, global_team):
        # Director is an Admin-based role: directors see every global teamspace and may assign its directors
        client = client_for(people["director"])
        response = client.get(kpi_url(workspace, "directors/"))
        assert response.data["can_assign"] is True
        assert str(global_team.id) in [item["id"] for item in response.data["teams"]]
        assert [item["id"] for item in response.data["directed_teams"]] == [str(team.id)]
        response = client.patch(
            kpi_url(workspace, f"directors/{global_team.id}/"),
            {"director_ids": [str(people["director2"].id)]},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        data = client_for(people["dev1"]).get(kpi_url(workspace, "directors/")).data
        assert data["teams"] == [] and data["directed_teams"] == []

    @pytest.mark.django_db
    def test_a_director_who_loses_the_role_can_no_longer_rate(self, workspace, project, team, people):
        # back to an ordinary member
        WorkspaceMember.objects.filter(workspace=workspace, member=people["director"]).update(custom_role=None, role=15)
        panel = client_for(people["director"]).get(ratings_url(workspace, project, team)).data
        assert panel["evaluator_role"] is None

    @pytest.mark.django_db
    def test_one_person_directs_several_teamspaces_but_never_the_ceo(
        self, session_client, workspace, people, global_team
    ):
        url = kpi_url(workspace, "directors/")
        dba = GlobalTeam.objects.create(workspace=workspace, name="DBA")
        # people["director"] already directs Core API, and can direct DBA too
        response = session_client.patch(
            f"{url}{dba.id}/", {"director_ids": [str(people["director"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert directors_of(dba) == directors_of(global_team) == {str(people["director"].id)}

        # the C-Suite is never offered nor accepted
        ceo_role = next(role for role in ensure_roles(workspace.id) if role.key == "ceo")
        ceo = make_user("ceo")
        WorkspaceMember.objects.create(workspace=workspace, member=ceo, role=20, custom_role=ceo_role)
        data = session_client.get(url).data
        assert str(ceo.id) not in data["eligible_director_ids"] and str(ceo.id) in data["ceo_ids"]
        design = GlobalTeam.objects.create(workspace=workspace, name="Design")
        response = session_client.patch(f"{url}{design.id}/", {"director_ids": [str(ceo.id)]}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error"] == "C-Suite members can't be directors."

    @pytest.mark.django_db
    def test_the_first_director_rating_of_the_lead_stands_for_its_cycle(
        self, session_client, workspace, project, team, people, global_team
    ):
        both = [str(people["director"].id), str(people["director2"].id)]
        session_client.patch(kpi_url(workspace, f"directors/{global_team.id}/"), {"director_ids": both}, format="json")
        url = ratings_url(workspace, project, team)
        panel = client_for(people["director"]).get(url).data
        key = panel["rating_dimensions"][0]["key"]
        rating = {"ratings": [{"member_id": str(team.lead_id), "dimension_key": key, "score": 80}]}

        assert client_for(people["director"]).post(url, rating, format="json").status_code == 201
        # the other director can't replace it this cycle, and neither can the first
        for director in ("director2", "director"):
            refused = client_for(people[director]).post(
                url, {"ratings": [{**rating["ratings"][0], "score": 40}]}, format="json"
            )
            assert refused.status_code == status.HTTP_409_CONFLICT
            assert "already rated" in refused.data["error"] and "next rating opens on" in refused.data["error"]
        lead_row = next(row for row in client_for(people["director2"]).get(url).data["members"] if row["is_lead"])
        assert lead_row["ratings"][key]["score"] == 80 and lead_row["ratings"][key]["locked"] is True

        # once the cycle is over, a director rates again
        KPIMemberRating.objects.filter(team=team).update(rated_at=timezone.now() - timedelta(days=16))
        assert client_for(people["director2"]).post(url, rating, format="json").status_code == 201


@pytest.mark.contract
class TestKPIScreensInputAndEdges:
    def versions(self, session_client, workspace):
        templates = session_client.get(kpi_url(workspace, "templates/")).data
        development = next(item for item in templates["templates"] if item["key"] == "development")
        return development["versions"]

    @pytest.mark.django_db
    def test_version_editing_errors(self, session_client, workspace):
        active = self.versions(session_client, workspace)[0]
        url = kpi_url(workspace, f"templates/development/versions/{active['id']}/")
        unknown = kpi_url(workspace, f"templates/no_such_template/versions/{active['id']}/")
        assert session_client.patch(unknown, {}, format="json").status_code == 404
        assert session_client.post(unknown, {}, format="json").status_code == 404
        assert session_client.delete(unknown).status_code == 404
        bad = session_client.patch(url, {"schedule_rules": {"day_cost_rate": "lots"}}, format="json")
        assert bad.status_code == 400
        draft = session_client.patch(url, {"notes": "try"}, format="json").data["version"]
        draft_url = kpi_url(workspace, f"templates/development/versions/{draft['id']}/")
        session_client.patch(
            draft_url, {"dimensions": [{"key": draft["dimensions"][0]["key"], "weight": 1}]}, format="json"
        )
        assert session_client.delete(draft_url).status_code == 204  # a draft can be thrown away

    @pytest.mark.django_db
    def test_scores_screens_without_a_run(self, session_client, workspace, people, team):
        assert session_client.get(kpi_url(workspace, "calculation/")).status_code == 200
        board = session_client.get(kpi_url(workspace, "leaderboard/"))
        assert board.status_code == 200
        filters = {"team_id": str(team.id), "template": "development", "global_team_id": str(uuid4())}
        assert session_client.get(kpi_url(workspace, "leaderboard/"), filters).status_code == 200
        card = session_client.get(kpi_url(workspace, f"members/{people['dev1'].id}/scorecard/"))
        assert card.status_code == 200 and card.data["snapshots"] == []

    @pytest.mark.django_db
    def test_a_run_that_cannot_be_queued(self, session_client, workspace, isolated_services):
        isolated_services["delay"].side_effect = ConnectionError("broker down")
        response = session_client.post(kpi_url(workspace, "calculation/"), {}, format="json")
        assert response.status_code >= 500
        run = KPICalculationRun.objects.filter(workspace=workspace).latest("started_at")
        assert run.status == "failed" and "could not be queued" in run.error
        # the lock was let go, so the next try isn't blocked
        isolated_services["delay"].side_effect = None
        assert session_client.post(kpi_url(workspace, "calculation/"), {}, format="json").status_code == 202

    @pytest.mark.django_db
    def test_guests_see_only_their_own_scorecard(self, workspace, people):
        guest = make_user("guest")
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        assert client_for(guest).get(kpi_url(workspace, f"members/{people['dev1'].id}/scorecard/")).status_code == 403

    @pytest.mark.django_db
    def test_custom_template_input_checks(self, session_client, workspace):
        url = kpi_url(workspace, "custom-templates/")
        assert (
            session_client.post(url, {"name": "", "base_template_key": "development"}, format="json").status_code == 400
        )
        too_long = {"name": "Ops", "description": "d" * 1001, "base_template_key": "development"}
        assert session_client.post(url, too_long, format="json").status_code == 400
        assert (
            session_client.post(url, {"name": "!!!", "base_template_key": "development"}, format="json").status_code
            == 400
        )
        assert (
            session_client.post(
                url, {"name": "Development", "base_template_key": "development"}, format="json"
            ).status_code
            == 400
        )
        created = session_client.post(url, {"name": "Ops KPI", "base_template_key": "development"}, format="json")
        assert created.status_code == 201
        detail = kpi_url(workspace, "custom-templates/ops_kpi/")
        assert session_client.patch(detail, {"name": ""}, format="json").status_code == 400
        assert session_client.patch(detail, {"description": "d" * 1001}, format="json").status_code == 400
        renamed = session_client.patch(detail, {"name": "Operations KPI", "description": "Ops"}, format="json")
        assert renamed.status_code == 200 and renamed.data["name"] == "Operations KPI"
