"""Contract tests for the workspace estimate scale (plane.utils.estimate_scale)."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    CycleIssue,
    Estimate,
    EstimatePoint,
    EstimateScalePoints,
    Issue,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    WorkspaceMember,
)
from plane.utils.estimate_scale import sync_project_estimate


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.issue.base.issue_activity.delay"),
        mock.patch("plane.app.views.issue.base.model_activity.delay"),
        mock.patch("plane.app.views.issue.base.issue_description_version_task.delay"),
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
    project = Project.objects.create(name="Scale", identifier="SCL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def people(db, workspace, project):
    """A project member, a project admin and a teamspace lead, all workspace members (not admins)."""
    result = {}
    for key, role in [("member", 15), ("project_admin", 20), ("lead", 15)]:
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
        result[key] = user
    team = ProjectTeam.objects.create(project=project, name="Core", lead=result["lead"])
    ProjectTeamMember.objects.create(team=team, member=result["lead"], project=project)
    return result


@pytest.fixture
def states(db, project):
    return {
        group: State.objects.create(name=group.title(), project=project, workspace=project.workspace, group=group)
        for group in ("unstarted", "started", "completed")
    }


def level(project, key):
    return EstimatePoint.objects.get(estimate__project=project, estimate__is_workspace_scale=True, key=key)


def scale_url(workspace, path=""):
    return f"/api/workspaces/{workspace.slug}/estimate-scale/{path}"


def issue_url(workspace, project, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/"


@pytest.mark.contract
class TestProjectsFollowTheScale:
    @pytest.mark.django_db
    def test_a_new_project_gets_the_six_default_levels(self, project):
        project.refresh_from_db()
        estimate = Estimate.objects.get(pk=project.estimate_id)
        assert estimate.is_workspace_scale and estimate.type == "categories"
        values = list(EstimatePoint.objects.filter(estimate=estimate).order_by("key").values_list("value", flat=True))
        assert values == ["XS", "S", "M", "L", "XL", "XXL"]

    @pytest.mark.django_db
    def test_points_carry_their_kpi_value(self, session_client, workspace, project):
        response = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/estimates/")
        assert response.status_code == status.HTTP_200_OK
        points = sorted(response.data[0]["points"], key=lambda point: point["key"])
        assert [point["kpi_points"] for point in points] == [1, 2, 3, 5, 8, 10]
        assert [point["kpi_percentage"] for point in points] == [10, 20, 30, 50, 80, 100]

    @pytest.mark.django_db
    def test_older_estimates_are_retired_and_work_items_keep_their_position(self, workspace, project, states):
        project.refresh_from_db()
        managed_id = project.estimate_id
        old = Estimate.objects.create(name="Old", project=project, type="points")
        old_point = EstimatePoint.objects.create(estimate=old, key=3, value="5", project=project)
        issue = Issue.objects.create(name="Old", project=project, state=states["unstarted"], estimate_point=old_point)
        Project.objects.filter(pk=project.pk).update(estimate=old)
        project.refresh_from_db()

        sync_project_estimate(project)

        issue.refresh_from_db()
        assert issue.estimate_point_id == level(project, 3).id
        assert Project.objects.get(pk=project.pk).estimate_id == managed_id
        assert not Estimate.objects.filter(pk=old.pk).exists()

    @pytest.mark.django_db
    def test_project_estimates_cannot_be_changed_per_project(self, session_client, workspace, project):
        project.refresh_from_db()
        base = f"/api/workspaces/{workspace.slug}/projects/{project.id}/estimates/"
        point = level(project, 1)
        responses = [
            session_client.post(
                base, {"estimate": {"name": "Mine", "type": "points"}, "estimate_points": []}, format="json"
            ),
            session_client.patch(
                f"{base}{project.estimate_id}/", {"estimate_points": [{"id": str(point.id)}]}, format="json"
            ),
            session_client.delete(f"{base}{project.estimate_id}/"),
            session_client.post(
                f"{base}{project.estimate_id}/estimate-points/", {"key": 7, "value": "Z"}, format="json"
            ),
            session_client.patch(
                f"{base}{project.estimate_id}/estimate-points/{point.id}/", {"value": "Tiny"}, format="json"
            ),
            session_client.delete(f"{base}{project.estimate_id}/estimate-points/{point.id}/"),
        ]
        assert all(response.status_code == status.HTTP_400_BAD_REQUEST for response in responses)
        point.refresh_from_db()
        assert point.value == "XS"

        # nor switched off or swapped through the project
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/", {"estimate": None}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert Project.objects.get(pk=project.pk).estimate_id == project.estimate_id


@pytest.mark.contract
class TestWorkspaceScale:
    @pytest.mark.django_db
    def test_everyone_reads_it_and_sees_where_they_may_estimate(self, session_client, workspace, project, people):
        admin = session_client.get(scale_url(workspace)).data
        assert admin["is_admin"] and admin["can_estimate_all"]
        assert [item["name"] for item in admin["levels"]] == ["XS", "S", "M", "L", "XL", "XXL"]

        member = client_for(people["member"]).get(scale_url(workspace)).data
        assert not member["is_admin"] and member["can_estimate_project_ids"] == []
        lead = client_for(people["lead"]).get(scale_url(workspace)).data
        assert lead["can_estimate_project_ids"] == [str(project.id)]

    @pytest.mark.django_db
    def test_admin_renames_the_levels_everywhere_and_work_items_keep_their_level(
        self, session_client, workspace, project, states
    ):
        second = Project.objects.create(name="Second", identifier="SEC", workspace=workspace)
        issue = Issue.objects.create(
            name="Task", project=project, state=states["unstarted"], estimate_point=level(project, 4)
        )
        names = ["Quick Fix", "Small Task", "Standard", "Complex", "Major", "Epic"]
        response = session_client.put(
            scale_url(workspace),
            {"template": "custom", "type": "categories", "levels": [{"name": name} for name in names]},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert [item["name"] for item in response.data["levels"]] == names
        for each in (project, second):
            values = EstimatePoint.objects.filter(estimate__project=each, estimate__is_workspace_scale=True)
            assert list(values.order_by("key").values_list("value", flat=True)) == names
        issue.refresh_from_db()
        assert issue.estimate_point.value == "Complex"

    @pytest.mark.django_db
    def test_switching_to_points_changes_every_project(self, session_client, workspace, project):
        response = session_client.put(
            scale_url(workspace),
            {"template": "fibonacci", "levels": [{"name": name} for name in ["1", "2", "3", "5", "8", "13"]]},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK and response.data["type"] == "points"
        project.refresh_from_db()
        assert Estimate.objects.get(pk=project.estimate_id).type == "points"

    @pytest.mark.django_db
    def test_only_workspace_admins_change_it(self, workspace, project, people):
        client = client_for(people["project_admin"])
        body = {"template": "t_shirt_sizes", "levels": [{"name": name} for name in ["A", "B", "C", "D", "E", "F"]]}
        assert client.put(scale_url(workspace), body, format="json").status_code == status.HTTP_403_FORBIDDEN
        today = timezone.localdate().isoformat()
        response = client.post(
            scale_url(workspace, "points/"), {"effective_from": today, "points": [1, 2, 3, 4, 5, 6]}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_points_apply_from_a_date_and_never_to_the_past(self, session_client, workspace, project):
        url = scale_url(workspace, "points/")
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        past = session_client.post(url, {"effective_from": yesterday, "points": [1, 2, 3, 5, 8, 12]}, format="json")
        assert past.status_code == status.HTTP_400_BAD_REQUEST
        flat = session_client.post(url, {"effective_from": tomorrow, "points": [1, 2, 2, 5, 8, 12]}, format="json")
        assert flat.status_code == status.HTTP_400_BAD_REQUEST

        response = session_client.post(url, {"effective_from": tomorrow, "points": [1, 2, 3, 5, 8, 12]}, format="json")
        assert response.status_code == status.HTTP_200_OK
        # today's points are unchanged until tomorrow
        assert response.data["levels"][5]["kpi_points"] == 10
        assert [item["points"][-1] for item in response.data["points_versions"]] == [10, 12]

        cancelled = session_client.delete(f"{url}?effective_from={tomorrow}")
        assert cancelled.status_code == status.HTTP_200_OK and len(cancelled.data["points_versions"]) == 1


@pytest.mark.contract
class TestWorkspaceEstimatesList:
    @pytest.mark.django_db
    def test_points_show_the_day_they_start(self, session_client, workspace, project):
        url = f"/api/workspaces/{workspace.slug}/estimates/"

        def top(data):
            return max(point["kpi_points"] for point in data[0]["points"])

        assert top(session_client.get(url).data) == 10
        # planned points reaching their start date: nothing calls the API, the list must still show them
        EstimateScalePoints.objects.create(
            workspace=workspace, effective_from=timezone.localdate(), points=[1, 2, 3, 5, 8, 12]
        )
        assert top(session_client.get(url).data) == 12


@pytest.mark.contract
class TestWhoSetsTheEstimate:
    @pytest.mark.django_db
    def test_members_cannot_set_it_but_admins_and_leads_can(self, workspace, project, people, states):
        issue = Issue.objects.create(name="Task", project=project, state=states["unstarted"])
        url = issue_url(workspace, project, issue)

        refused = client_for(people["member"]).patch(url, {"estimate_point": str(level(project, 2).id)}, format="json")
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        for key, value in (("project_admin", 2), ("lead", 3)):
            response = client_for(people[key]).patch(
                url, {"estimate_point": str(level(project, value).id)}, format="json"
            )
            assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
        issue.refresh_from_db()
        assert issue.estimate_point_id == level(project, 3).id

        # other changes by members still work, including resending the same estimate
        response = client_for(people["member"]).patch(
            url, {"name": "Renamed", "estimate_point": str(level(project, 3).id)}, format="json"
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_members_cannot_create_work_items_with_an_estimate(self, workspace, project, people, states):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/"
        client = client_for(people["member"])
        body = {"name": "New", "state_id": str(states["unstarted"].id)}
        refused = client.post(url, {**body, "estimate_point": str(level(project, 6).id)}, format="json")
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert client.post(url, body, format="json").status_code == status.HTTP_201_CREATED

    @pytest.mark.django_db
    def test_it_locks_once_work_starts_except_for_workspace_admins(
        self, session_client, workspace, project, people, states
    ):
        issue = Issue.objects.create(
            name="Task", project=project, state=states["started"], estimate_point=level(project, 2)
        )
        url = issue_url(workspace, project, issue)
        locked = client_for(people["lead"]).patch(url, {"estimate_point": str(level(project, 6).id)}, format="json")
        assert locked.status_code == status.HTTP_400_BAD_REQUEST
        response = session_client.patch(url, {"estimate_point": str(level(project, 4).id)}, format="json")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        issue.refresh_from_db()
        assert issue.estimate_point_id == level(project, 4).id


@pytest.mark.contract
class TestChartsAddUpKpiPoints:
    @pytest.mark.django_db
    def test_cycle_progress_uses_kpi_points_for_categories(
        self, session_client, workspace, project, states, create_user
    ):
        cycle = Cycle.objects.create(name="Sprint", project=project, workspace=workspace, owned_by=create_user)
        for key, state in ((5, "completed"), (6, "unstarted"), (None, "unstarted")):
            issue = Issue.objects.create(
                name=f"Item {key}",
                project=project,
                state=states[state],
                estimate_point=level(project, key) if key else None,
            )
            CycleIssue.objects.create(cycle=cycle, issue=issue, project=project, workspace=workspace)

        response = session_client.get(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/cycles/{cycle.id}/progress/"
        )
        assert response.status_code == status.HTTP_200_OK
        # XL (8) + XXL (10); the unestimated item adds nothing
        assert response.data["total_estimate_points"] == 18
        assert response.data["completed_estimate_points"] == 8
