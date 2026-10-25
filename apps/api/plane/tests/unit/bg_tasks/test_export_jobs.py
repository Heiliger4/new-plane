"""Exports: work item exports (CSV, JSON, XLSX, zipped, private in storage) and analytics exports by email."""

import io
import json
import zipfile
from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.core import mail
from django.utils import timezone
from openpyxl import load_workbook

from plane.bgtasks.analytic_plot_export import analytic_export_task, export_analytics_to_csv_email
from plane.bgtasks.export_task import create_zip_file, issue_export_task
from plane.db.models import (
    Cycle,
    CycleIssue,
    ExporterHistory,
    Issue,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    IssueLink,
    IssueRelation,
    IssueSubscriber,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)
from plane.utils.porters.formatters import CSVFormatter, JSONFormatter, XLSXFormatter

MAIL_SETTINGS = ("localhost", "", "", "25", "0", "0", "noreply@eaglelion.local")


@pytest.fixture
def data(db, workspace, create_user):
    project = Project.objects.create(name="Exp", identifier="EXP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    done = State.objects.create(name="Done", project=project, workspace=workspace, group="completed")
    label = Label.objects.create(name="bug", project=project, workspace=workspace)
    cycle = Cycle.objects.create(
        name="S1",
        project=project,
        owned_by=create_user,
        start_date=timezone.now() - timedelta(days=2),
        end_date=timezone.now() + timedelta(days=5),
    )
    module = Module.objects.create(name="M1", project=project)
    first = Issue.objects.create(
        name="Login fails",
        project=project,
        state=todo,
        priority="high",
        created_by=create_user,
        start_date=timezone.now().date(),
        target_date=timezone.now().date(),
    )
    second = Issue.objects.create(name="=SUM(A1)", project=project, state=done, priority="low", parent=first)
    for issue in (first, second):
        IssueLabel.objects.create(issue=issue, label=label, project=project)
        IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project)
        CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)
        ModuleIssue.objects.create(module=module, issue=issue, project=project)
    IssueComment.objects.create(issue=first, project=project, comment_html="<p>Seen</p>", actor=create_user)
    IssueLink.objects.create(issue=first, project=project, url="https://example.com/ticket")
    IssueSubscriber.objects.create(issue=first, project=project, subscriber=create_user)
    IssueRelation.objects.create(issue=first, related_issue=second, project=project, relation_type="blocked_by")
    return {"workspace": workspace, "project": project, "user": create_user, "first": first, "second": second}


def export(data, provider, multiple=False, project_ids=None, user=None):
    history = ExporterHistory.objects.create(
        workspace=data["workspace"],
        project=project_ids or [str(data["project"].id)],
        provider=provider,
        initiated_by=user or data["user"],
        token=uuid4().hex,
    )
    uploaded = {}

    def keep(zip_file, bucket, name, **kwargs):
        uploaded["zip"] = zip_file.getvalue()
        uploaded["name"] = name
        uploaded["args"] = kwargs

    with mock.patch("plane.bgtasks.export_task.boto3.client") as client:
        client.return_value.upload_fileobj.side_effect = keep
        issue_export_task(
            provider=provider,
            workspace_id=data["workspace"].id,
            project_ids=project_ids or [str(data["project"].id)],
            token_id=history.token,
            multiple=multiple,
            slug=data["workspace"].slug,
        )
    history.refresh_from_db()
    return history, uploaded


def unzip(uploaded):
    archive = zipfile.ZipFile(io.BytesIO(uploaded["zip"]))
    return {name: archive.read(name) for name in archive.namelist()}


@pytest.mark.unit
class TestWorkItemExports:
    @pytest.mark.django_db
    @pytest.mark.parametrize("provider", ["csv", "json", "xlsx"])
    def test_each_format_is_zipped_and_stored_privately(self, data, provider):
        history, uploaded = export(data, provider)
        assert history.status == "completed", history.reason
        assert history.url == "" and history.key == uploaded["name"]
        assert "ACL" not in uploaded["args"].get("ExtraArgs", {})  # never public
        ((name, content),) = unzip(uploaded).items()
        assert name.endswith(f".{provider}")
        if provider == "json":
            rows = json.loads(content)
            assert {row["Name"] if "Name" in row else row.get("name") for row in rows} >= {"Login fails"}
        elif provider == "csv":
            text = content.decode()
            assert "Login fails" in text
            assert "'=SUM(A1)" in text  # formulas are neutralised
        else:
            sheet = load_workbook(io.BytesIO(content)).active
            assert any("Login fails" in str(cell.value) for row in sheet.iter_rows() for cell in row)

    @pytest.mark.django_db
    def test_one_file_per_project(self, data, create_user):
        other = Project.objects.create(
            name="Two", identifier="TWO", workspace=data["workspace"], created_by=create_user
        )
        ProjectMember.objects.create(project=other, member=create_user, role=20, is_active=True)
        ids = [str(data["project"].id), str(other.id)]
        history, uploaded = export(data, "csv", multiple=True, project_ids=ids)
        assert history.status == "completed"
        assert len(unzip(uploaded)) == 2

    @pytest.mark.django_db
    def test_only_projects_the_person_is_in(self, data):
        uid = uuid4().hex[:6]
        outsider = User.objects.create(email=f"x-{uid}@eaglelionsystems.com", username=f"x_{uid}")
        WorkspaceMember.objects.create(workspace=data["workspace"], member=outsider, role=15)
        history, uploaded = export(data, "json", user=outsider)
        assert history.status == "completed"
        ((_, content),) = unzip(uploaded).items()
        assert json.loads(content) == []

    @pytest.mark.django_db
    def test_unknown_format_fails_cleanly(self, data):
        history, uploaded = export(data, "pdf")
        assert history.status == "failed" and "Unsupported" in history.reason
        assert uploaded == {}

    @pytest.mark.django_db
    def test_storage_errors_are_recorded(self, data):
        history = ExporterHistory.objects.create(
            workspace=data["workspace"],
            project=[str(data["project"].id)],
            provider="csv",
            initiated_by=data["user"],
            token=uuid4().hex,
        )
        with mock.patch("plane.bgtasks.export_task.boto3.client", side_effect=RuntimeError("storage down")):
            issue_export_task("csv", data["workspace"].id, [str(data["project"].id)], history.token, False, "s")
        history.refresh_from_db()
        assert history.status == "failed" and "storage down" in history.reason

    @pytest.mark.django_db
    def test_aws_storage_without_minio(self, data, settings):
        settings.USE_MINIO = False
        for endpoint in ("https://s3.example.com", ""):
            settings.AWS_S3_ENDPOINT_URL = endpoint
            history, uploaded = export(data, "csv")
            assert history.status == "completed" and uploaded

    def test_zip_holds_every_file(self):
        archive = zipfile.ZipFile(create_zip_file([("a.csv", "x"), ("b.xlsx", b"y")]))
        assert sorted(archive.namelist()) == ["a.csv", "b.xlsx"]


@pytest.mark.unit
class TestAnalyticsExports:
    def send(self, data, **params):
        with mock.patch("plane.bgtasks.analytic_plot_export.get_email_configuration", return_value=MAIL_SETTINGS):
            analytic_export_task(email="boss@eaglelion.local", data=params, slug=data["workspace"].slug)
        assert len(mail.outbox) == 1, params
        message = mail.outbox.pop()
        assert message.to == ["boss@eaglelion.local"]
        ((name, content, _),) = message.attachments
        assert name.endswith("-analytics.csv")
        return content

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "x_axis",
        [
            "priority",
            "state_id",
            "labels__id",
            "assignees__id",
            "issue_cycle__cycle_id",
            "issue_module__module_id",
            "target_date",
        ],
    )
    def test_by_dimension(self, data, x_axis):
        content = self.send(data, x_axis=x_axis, y_axis="issue_count")
        assert len(content.strip().splitlines()) >= 2

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "x_axis,segment",
        [
            ("priority", "state_id"),
            ("state_id", "labels__id"),
            ("labels__id", "assignees__id"),
            ("assignees__id", "issue_cycle__cycle_id"),
            ("issue_cycle__cycle_id", "issue_module__module_id"),
            ("issue_module__module_id", "priority"),
        ],
    )
    def test_segmented(self, data, x_axis, segment):
        content = self.send(data, x_axis=x_axis, y_axis="issue_count", segment=segment)
        assert len(content.strip().splitlines()) >= 2

    @pytest.mark.django_db
    def test_estimates(self, data):
        assert self.send(data, x_axis="priority", y_axis="estimate")

    @pytest.mark.django_db
    def test_a_failing_mail_server_is_logged(self, data):
        with (
            mock.patch("plane.bgtasks.analytic_plot_export.get_email_configuration", return_value=MAIL_SETTINGS),
            mock.patch("plane.bgtasks.analytic_plot_export.EmailMultiAlternatives.send", side_effect=OSError),
        ):
            analytic_export_task(email="a@b.c", data={"x_axis": "priority", "y_axis": "issue_count"}, slug="x")
        assert mail.outbox == []

    @pytest.mark.django_db
    def test_table_exports(self, data):
        with mock.patch("plane.bgtasks.analytic_plot_export.get_email_configuration", return_value=MAIL_SETTINGS):
            export_analytics_to_csv_email(
                data=[{"name": "Alpha", "count": 3}],
                headers=["Name", "Count"],
                keys=["name", "count"],
                email="boss@eaglelion.local",
                slug="ws",
            )
        ((_, content, _),) = mail.outbox.pop().attachments
        assert "Alpha" in content and "Count" in content


@pytest.mark.unit
class TestFormatters:
    rows = [
        {"name": "A", "tags": ["x", "y"], "meta": {"k": "v"}, "n": 1},
        {"name": "=CMD()", "tags": [], "meta": {}, "n": None},
    ]

    def test_json_round_trip(self):
        formatter = JSONFormatter()
        assert formatter.decode(formatter.encode(self.rows)) == self.rows
        assert formatter.extension == "json"

    def test_csv_round_trip_and_formula_neutralising(self):
        formatter = CSVFormatter()
        text = formatter.encode(self.rows)
        assert "'=CMD()" in text
        decoded = formatter.decode(text)
        assert decoded[0]["name"] == "A" and formatter.extension == "csv"
        assert CSVFormatter(flatten=False, prettify_headers=False).encode(self.rows)
        assert CSVFormatter().encode([]) == ""

    def test_xlsx_round_trip(self):
        formatter = XLSXFormatter()
        content = formatter.encode(self.rows)
        decoded = formatter.decode(content)
        assert decoded[0]["name"] == "A" and formatter.extension == "xlsx"
        assert XLSXFormatter(prettify_headers=False).encode([]) is not None
