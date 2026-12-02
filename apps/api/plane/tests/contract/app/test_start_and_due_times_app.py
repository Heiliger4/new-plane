"""Work items and modules: an optional time of day (hours and minutes) for the start and due dates."""

from datetime import date, time
from uuid import uuid4

import pytest
from rest_framework import serializers, status
from rest_framework.test import APIClient

from plane.bgtasks.issue_activities_task import track_start_time, track_target_time
from plane.db.models import Issue, Module, Project, ProjectMember, State
from plane.utils.permissions.work_items import PROJECT_ADMIN_FIELDS, PROPERTIES
from plane.utils.schedule import apply_schedule_rules


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Times", identifier="TIM", workspace=workspace, created_by=create_user, module_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    return {
        "project": project,
        "admin": client_for(create_user),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


@pytest.mark.contract
class TestWorkItemTimes:
    @pytest.mark.django_db
    def test_create_with_times_and_read_them_back(self, setup):
        admin, base = setup["admin"], setup["base"]
        created = admin.post(
            f"{base}/issues/",
            {
                "name": "Release",
                "start_date": "2026-12-03",
                "start_time": "09:30",
                "target_date": "2026-12-03",
                "target_time": "17:45",
            },
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        issue = Issue.objects.get(id=created.data["id"])
        assert issue.start_time == time(9, 30)
        assert issue.target_time == time(17, 45)

        detail = admin.get(f"{base}/issues/{issue.id}/")
        assert detail.status_code == status.HTTP_200_OK
        assert detail.data["start_time"].startswith("09:30")
        assert detail.data["target_time"].startswith("17:45")

        listed = admin.get(f"{base}/issues/")
        assert listed.status_code == status.HTTP_200_OK
        row = next(item for item in listed.data["results"] if str(item["id"]) == str(issue.id))
        assert str(row["start_time"]).startswith("09:30")
        assert str(row["target_time"]).startswith("17:45")

    @pytest.mark.django_db
    def test_dates_without_times_still_work(self, setup):
        admin, base = setup["admin"], setup["base"]
        created = admin.post(f"{base}/issues/", {"name": "Plain", "target_date": "2026-12-10"}, format="json")
        assert created.status_code == status.HTTP_201_CREATED, created.data
        issue = Issue.objects.get(id=created.data["id"])
        assert issue.target_date == date(2026, 12, 10)
        assert issue.target_time is None

    @pytest.mark.django_db
    def test_set_and_clear_the_due_time(self, setup):
        admin, base = setup["admin"], setup["base"]
        issue = Issue.objects.create(name="Item", project=setup["project"], target_date=date(2026, 12, 10))
        url = f"{base}/issues/{issue.id}/"

        assert admin.patch(url, {"target_time": "14:00"}, format="json").status_code == status.HTTP_204_NO_CONTENT
        issue.refresh_from_db()
        assert issue.target_time == time(14, 0)

        # clearing the date clears its time
        assert admin.patch(url, {"target_date": None}, format="json").status_code == status.HTTP_204_NO_CONTENT
        issue.refresh_from_db()
        assert issue.target_date is None
        assert issue.target_time is None

    @pytest.mark.django_db
    def test_a_time_needs_a_date(self, setup):
        admin, base = setup["admin"], setup["base"]
        issue = Issue.objects.create(name="Item", project=setup["project"])
        response = admin.patch(f"{base}/issues/{issue.id}/", {"target_time": "14:00"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        issue.refresh_from_db()
        assert issue.target_time is None

    @pytest.mark.django_db
    def test_start_time_after_due_time_on_the_same_day_is_refused(self, setup):
        admin, base = setup["admin"], setup["base"]
        issue = Issue.objects.create(
            name="Item",
            project=setup["project"],
            start_date=date(2026, 12, 10),
            target_date=date(2026, 12, 10),
            target_time=time(12, 0),
        )
        url = f"{base}/issues/{issue.id}/"
        assert admin.patch(url, {"start_time": "13:00"}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        assert admin.patch(url, {"start_time": "11:00"}, format="json").status_code == status.HTTP_204_NO_CONTENT
        # on different days any times are fine
        assert (
            admin.patch(url, {"target_date": "2026-12-11", "start_time": "23:00"}, format="json").status_code
            == status.HTTP_204_NO_CONTENT
        )


@pytest.mark.contract
class TestModuleTimes:
    @pytest.mark.django_db
    def test_create_list_and_update_module_times(self, setup):
        admin, base = setup["admin"], setup["base"]
        created = admin.post(
            f"{base}/modules/",
            {"name": "Phase 1", "start_date": "2026-12-01", "start_time": "08:00", "target_date": "2026-12-20"},
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        module = Module.objects.get(id=created.data["id"])
        assert module.start_time == time(8, 0)
        assert module.target_time is None

        updated = admin.patch(f"{base}/modules/{module.id}/", {"target_time": "18:30"}, format="json")
        assert updated.status_code == status.HTTP_200_OK, updated.data
        module.refresh_from_db()
        assert module.target_time == time(18, 30)

        listed = admin.get(f"{base}/modules/")
        row = next(item for item in listed.data if str(item["id"]) == str(module.id))
        assert str(row["start_time"]).startswith("08:00")
        assert str(row["target_time"]).startswith("18:30")

    @pytest.mark.django_db
    def test_module_time_needs_a_date(self, setup):
        admin, base = setup["admin"], setup["base"]
        response = admin.post(f"{base}/modules/", {"name": "No date", "target_time": "10:00"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestScheduleRules:
    def test_rules(self):
        assert apply_schedule_rules({"target_date": date(2026, 1, 1), "target_time": time(9, 0)}) == {
            "target_date": date(2026, 1, 1),
            "target_time": time(9, 0),
        }
        with pytest.raises(serializers.ValidationError):
            apply_schedule_rules({"start_time": time(9, 0)})

        class Existing:
            start_date = date(2026, 1, 1)
            start_time = time(9, 0)
            target_date = None
            target_time = None

        assert apply_schedule_rules({"start_date": None}, Existing()) == {"start_date": None, "start_time": None}

    def test_times_follow_the_date_permissions(self):
        assert "start_time" in PROPERTIES["start_date"][1]
        assert "target_time" in PROPERTIES["target_date"][1]
        assert {"start_time", "target_time"} <= PROJECT_ADMIN_FIELDS

    def test_activity_records_time_changes_once(self):
        activities = []
        common = dict(issue_id=uuid4(), project_id=uuid4(), workspace_id=uuid4(), actor_id=uuid4(), epoch=0)
        # "09:30:00" (stored) and "09:30" (sent) are the same time: nothing recorded
        track_target_time({"target_time": "09:30"}, {"target_time": "09:30:00"}, issue_activities=activities, **common)
        assert activities == []
        track_target_time({"target_time": "10:00"}, {"target_time": "09:30:00"}, issue_activities=activities, **common)
        track_start_time({"start_time": None}, {"start_time": "08:00:00"}, issue_activities=activities, **common)
        assert [(a.field, a.old_value, a.new_value) for a in activities] == [
            ("target_time", "09:30", "10:00"),
            ("start_time", "08:00", ""),
        ]
