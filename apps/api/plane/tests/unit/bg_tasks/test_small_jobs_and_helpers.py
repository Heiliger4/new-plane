"""Small jobs and helpers: analytics date ranges, the time zone list, expired exports, recent visits, project emails."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from plane.bgtasks.exporter_expired_task import delete_old_s3_link
from plane.bgtasks.project_add_user_email_task import project_add_user_email
from plane.bgtasks.recent_visited_task import recent_visited_task
from plane.db.models import ExporterHistory, Project, ProjectMember, UserRecentVisit
from plane.utils.date_utils import get_analytics_date_range, get_analytics_filters, get_chart_period_range


@pytest.mark.unit
class TestDateRanges:
    def test_each_period(self):
        today = timezone.now().date()
        assert get_analytics_date_range(None) is None
        assert get_analytics_date_range("yesterday")["current"]["gte"].date() == today - timedelta(days=1)
        for name, days in (("last_7_days", 7), ("last_30_days", 30), ("last_3_months", 90)):
            period = get_analytics_date_range(name)
            assert period["current"]["gte"].date() == today - timedelta(days=days)
            assert period["previous"]["lte"].date() < period["current"]["gte"].date()
        custom = get_analytics_date_range("custom", "2026-01-01", "2026-01-31")
        assert custom["current"]["gte"].day == 1 and custom["current"]["lte"].day == 31
        assert get_analytics_date_range("custom", "01/01/2026", "2026-01-31") is None
        assert get_analytics_date_range("forever") is None
        assert get_chart_period_range(None) is None
        assert get_chart_period_range("last_7_days") == (today - timedelta(days=7), today)
        assert get_chart_period_range("forever") is None

    def test_filters_for_a_person(self):
        project_ids = f"{uuid4()},{uuid4()}"
        analytics = get_analytics_filters("acme", "user", "analytics", "last_7_days", project_ids)
        assert len(analytics["base_filters"]["project_id__in"]) == 2
        assert analytics["analytics_date_range"] and analytics["chart_period_range"] is None
        chart = get_analytics_filters("acme", "user", "chart", "yesterday")
        assert chart["chart_period_range"] and "project_id__in" not in chart["base_filters"]


@pytest.mark.unit
class TestSmallJobs:
    @pytest.mark.django_db
    def test_time_zone_list(self, db):
        response = APIClient().get("/api/timezones/")
        assert response.status_code == 200
        assert any(item["value"] == "Africa/Nairobi" for item in response.data["timezones"])

    @pytest.mark.django_db
    @pytest.mark.parametrize("use_minio", [True, False])
    def test_expired_export_links_are_removed(self, workspace, create_user, settings, use_minio):
        settings.USE_MINIO = use_minio
        old = ExporterHistory.objects.create(
            workspace=workspace,
            provider="csv",
            key="exports/old.csv",
            url="https://files.test/old",
            initiated_by=create_user,
        )
        ExporterHistory.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=9))
        fresh = ExporterHistory.objects.create(
            workspace=workspace,
            provider="csv",
            key="exports/new.csv",
            url="https://files.test/new",
            initiated_by=create_user,
        )
        with mock.patch("plane.bgtasks.exporter_expired_task.boto3.client") as client:
            delete_old_s3_link()
        client.return_value.delete_object.assert_called_once_with(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key="exports/old.csv"
        )
        old.refresh_from_db()
        fresh.refresh_from_db()
        assert old.url is None and fresh.url == "https://files.test/new"

    @pytest.mark.django_db
    def test_recent_visits_keep_the_latest_twenty(self, workspace, create_user):
        project = Project.objects.create(name="R", identifier="RVT", workspace=workspace)
        first = uuid4()
        recent_visited_task("issue", first, create_user.id, project.id, workspace.slug)
        recent_visited_task("issue", first, create_user.id, project.id, workspace.slug)  # a revisit, not a new row
        visits = UserRecentVisit.objects.filter(user=create_user, workspace=workspace)
        assert visits.count() == 1
        for _ in range(19):
            recent_visited_task("issue", uuid4(), create_user.id, project.id, workspace.slug)
        assert visits.count() == 20
        recent_visited_task("issue", uuid4(), create_user.id, project.id, workspace.slug)
        assert visits.count() == 20 and not visits.filter(entity_identifier=first).exists()
        assert recent_visited_task("issue", uuid4(), create_user.id, project.id, "no-such-workspace") is None

    @pytest.mark.django_db
    def test_added_to_a_project_email(self, workspace, create_user):
        project = Project.objects.create(name="Payroll", identifier="PAE", workspace=workspace)
        membership = ProjectMember.objects.create(project=project, member=create_user, role=15, is_active=True)
        project_add_user_email("https://eaglelion.test", membership.id, create_user.id)
        assert len(mail.outbox) == 1 and mail.outbox[0].to == [create_user.email]
        assert f"/projects/{project.id}/issues" in mail.outbox[0].alternatives[0][0]
        project_add_user_email("https://eaglelion.test", uuid4(), create_user.id)
        assert len(mail.outbox) == 1
