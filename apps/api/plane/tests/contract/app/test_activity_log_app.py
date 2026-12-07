"""The workspace activity log: every change is recorded, readable, grouped by day, kept 30 days, admins only."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.bgtasks.activity_log_task import trim_activity_logs
from plane.db.models import Project, ProjectMember, State, User, WorkspaceActivityLog, WorkspaceMember
from plane.utils.activity_log import changes_from_body, parse_path


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.issue.base.issue_activity.delay"),
        mock.patch("plane.app.views.issue.base.model_activity.delay"),
        mock.patch("plane.app.views.project.base.model_activity.delay"),
    ):
        yield


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


def log_url(workspace):
    return f"/api/workspaces/{workspace.slug}/activity-log/"


@pytest.mark.contract
class TestRecording:
    @pytest.mark.django_db
    def test_work_item_changes_are_recorded_with_names(self, workspace, project, session_client):
        todo = State.objects.create(name="Todo", project=project, group="unstarted", default=True)
        done = State.objects.create(name="Done", project=project, group="completed")
        base = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/"
        created = session_client.post(base, {"name": "Build the wallet", "state_id": str(todo.id)}, format="json")
        assert created.status_code == 201
        issue_id = created.data["id"]
        session_client.patch(f"{base}{issue_id}/", {"state_id": str(done.id)}, format="json")
        session_client.delete(f"{base}{issue_id}/")

        entries = list(WorkspaceActivityLog.objects.filter(workspace=workspace).order_by("created_at"))
        assert [(entry.action, entry.resource_type) for entry in entries] == [
            ("create", "issue"),
            ("update", "issue"),
            ("delete", "issue"),
        ]
        assert all("Build the wallet" in entry.resource_name for entry in entries)
        assert all(entry.project_name == "Wallet" for entry in entries)

        # the day view turns the state id into the state's name
        today = timezone.localtime(entries[0].created_at, timezone.get_fixed_timezone(180)).date().isoformat()
        day = session_client.get(log_url(workspace), {"date": today}).data
        update = next(entry for entry in day["entries"] if entry["action"] == "update")
        state_change = next(change for change in update["changes"] if change["field"] == "state_id")
        assert state_change["label"] == "State"
        assert state_change["value"][0]["name"] == "Done"
        # and says what it was before: Todo → Done
        assert state_change["from"][0]["name"] == "Todo"

    @pytest.mark.django_db
    def test_a_members_role_change_reads_from_and_to(self, workspace, create_user, session_client):
        from plane.utils.permissions.access import ensure_roles

        roles = {role.key: role for role in ensure_roles(workspace.id)}
        person = User.objects.create(email=f"{uuid4().hex}@example.com", username=uuid4().hex, display_name="tewodros")
        WorkspaceMember.objects.create(workspace=workspace, member=person, role=15)
        url = f"/api/workspaces/{workspace.slug}/roles/members/{person.id}/"
        changed = session_client.put(url, {"role_id": str(roles["guest"].id)}, format="json")
        assert changed.status_code == 200, changed.data

        entry = WorkspaceActivityLog.objects.get(workspace=workspace, resource_type="member")
        today = timezone.localtime(entry.created_at, timezone.get_fixed_timezone(180)).date().isoformat()
        day = session_client.get(log_url(workspace), {"date": today}).data
        role = next(c for e in day["entries"] if e["id"] == entry.id for c in e["changes"] if c["field"] == "role_id")
        assert (role["label"], role["from"], role["value"]) == ("Role", [roles["member"].name], [roles["guest"].name])

    @pytest.mark.django_db
    def test_reads_and_personal_preferences_are_not_activity(self, workspace, project, session_client):
        session_client.get(f"/api/workspaces/{workspace.slug}/projects/")
        session_client.post(
            f"/api/workspaces/{workspace.slug}/user-favorites/",
            {"entity_type": "project", "entity_identifier": str(project.id), "project_id": str(project.id)},
            format="json",
        )
        assert not WorkspaceActivityLog.objects.filter(workspace=workspace).exists()

    @pytest.mark.django_db
    def test_secrets_never_reach_the_log(self):
        changes = changes_from_body({"name": "x", "password": "hunter2", "api_key": "k", "description_html": "<p>"})
        fields = {change["field"] for change in changes}
        assert fields == {"name", "description_html"}
        assert next(change for change in changes if change["field"] == "description_html")["opaque"] is True

    def test_the_url_tells_what_was_acted_on(self):
        project_id, issue_id = str(uuid4()), str(uuid4())
        _, _, info = parse_path(f"/api/workspaces/acme/projects/{project_id}/issues/{issue_id}/comments/")
        assert (info["resource_type"], info["parent_type"], info["parent_id"]) == ("comment", "issue", issue_id)
        assert info["project_id"] == project_id
        _, _, info = parse_path(f"/api/workspaces/acme/projects/{project_id}/cycles/{issue_id}/archive/")
        assert (info["resource_type"], info["verb"]) == ("cycle", "archive")
        assert parse_path("/api/workspaces/acme/user-favorites/") is None
        assert parse_path("/api/users/me/") is None


@pytest.mark.contract
class TestReading:
    @pytest.mark.django_db
    def test_admins_see_days_and_members_do_not(self, workspace, create_user, session_client):
        WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=create_user,
            action="create",
            resource_type="project",
            resource_name="Wallet",
            method="POST",
            path="/api/workspaces/x/projects/",
            status_code=201,
        )
        WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=create_user,
            action="update",
            resource_type="project",
            resource_name="Old",
            method="PATCH",
            path="/api/workspaces/x/projects/",
            status_code=200,
            created_at=timezone.now() - timedelta(days=3),
        )
        data = session_client.get(log_url(workspace)).data
        assert data["retention_months"] == 6
        assert [day["total"] for day in data["days"]] == [1, 1]
        assert data["days"][0]["creates"] == 1 and data["days"][0]["people"][0]["count"] == 1

        uid = uuid4().hex[:8]
        member = User.objects.create(email=f"m-{uid}@eaglelionsystems.com", username=f"m_{uid}")
        WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
        assert client_for(member).get(log_url(workspace)).status_code == 403

    @pytest.mark.django_db
    def test_only_six_months_are_kept(self, workspace, create_user):
        old = WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=create_user,
            action="create",
            resource_type="project",
            method="POST",
            path="/x",
            status_code=201,
            created_at=timezone.now() - timedelta(days=190),
        )
        recent = WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=create_user,
            action="create",
            resource_type="project",
            method="POST",
            path="/x",
            status_code=201,
        )
        trim_activity_logs()
        assert not WorkspaceActivityLog.objects.filter(pk=old.pk).exists()
        assert WorkspaceActivityLog.objects.filter(pk=recent.pk).exists()


@pytest.fixture
def instance(db):
    import uuid as uuid_module

    from plane.license.models import Instance

    Instance.objects.update_or_create(
        id=Instance.objects.first().id if Instance.objects.exists() else uuid_module.uuid4(),
        defaults={
            "instance_name": "Test",
            "instance_id": str(uuid_module.uuid4()),
            "current_version": "1.0.0",
            "domain": "http://localhost:8000",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )


@pytest.fixture
def person(workspace):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"p-{uid}@eaglelionsystems.com", username=f"p_{uid}", first_name="Hana")
    user.set_password("A-strong-pass-123!")
    user.save()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.mark.contract
class TestAccountEvents:
    def browser(self):
        from django.test import Client

        return Client(HTTP_USER_AGENT="Mozilla/5.0 (X11; Linux x86_64) Chrome/130")

    @pytest.mark.django_db
    def test_sign_ins_and_failed_sign_ins_are_recorded(self, workspace, person, instance):
        from django.core.cache import cache

        cache.clear()
        client = self.browser()
        client.post("/auth/sign-in/", {"email": person.email, "password": "wrong-password"})
        client.post("/auth/sign-in/", {"email": person.email, "password": "A-strong-pass-123!"})
        events = list(
            WorkspaceActivityLog.objects.filter(workspace=workspace, resource_type="account")
            .order_by("created_at")
            .values_list("verb", flat=True)
        )
        assert events == ["sign-in-failed", "sign-in"]
        failed = WorkspaceActivityLog.objects.get(workspace=workspace, verb="sign-in-failed")
        assert {change["field"] for change in failed.changes} >= {"method", "reason"}
        assert "Chrome" in failed.user_agent

    @pytest.mark.django_db
    def test_two_factor_events_are_recorded(self, workspace, person):
        from django.core.cache import cache
        from django.test import override_settings

        from plane.utils import totp

        cache.clear()
        with override_settings(TWO_FACTOR_REQUIRED=True):
            client = self.browser()
            client.force_login(person)
            client.post("/api/users/me/two-factor/verify/", {"code": "000000"}, content_type="application/json")
            secret = client.post("/api/users/me/two-factor/setup/").json()["secret"]
            client.post("/api/users/me/two-factor/verify/", {"code": "000000"}, content_type="application/json")
            client.post(
                "/api/users/me/two-factor/verify/",
                {"code": totp.code_at(secret, totp.current_step())},
                content_type="application/json",
            )
        verbs = set(
            WorkspaceActivityLog.objects.filter(workspace=workspace, resource_type="account").values_list(
                "verb", flat=True
            )
        )
        assert {"two-factor-failed", "two-factor-setup"} <= verbs

    @pytest.mark.django_db
    def test_last_seen_lists_every_member(self, workspace, person, session_client):
        person.last_login = timezone.now()
        person.save()
        members = session_client.get(log_url(workspace)).data["members"]
        assert members[0]["id"] == str(person.id)
        assert members[0]["last_login"] is not None
        assert len(members) == 2


@pytest.mark.contract
class TestExport:
    def entry(self, workspace, actor, name, changes=None, **extra):
        return WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=actor,
            action="update",
            resource_type="issue",
            resource_name=name,
            project_name="Wallet",
            changes=changes or [],
            method="PATCH",
            path="/x",
            status_code=200,
            **extra,
        )

    @pytest.mark.django_db
    def test_csv_xlsx_and_rows_carry_readable_entries(self, workspace, project, create_user, session_client):
        import io

        from openpyxl import load_workbook

        done = State.objects.create(name="Done", project=project, group="completed")
        self.entry(workspace, create_user, "WAL-1 Build the wallet", [{"field": "state_id", "value": str(done.id)}])
        self.entry(workspace, create_user, "=HYPERLINK(1)")
        url = f"/api/workspaces/{workspace.slug}/activity-log/export/"

        csv_response = session_client.get(url, {"file": "csv"})
        assert csv_response.status_code == 200
        assert "attachment" in csv_response["Content-Disposition"]
        text = csv_response.content.decode("utf-8-sig")
        assert "WAL-1 Build the wallet" in text and "State: Done" in text
        assert "'=HYPERLINK(1)" in text  # spreadsheet formulas are neutralised

        xlsx = session_client.get(url, {"file": "xlsx"})
        sheet = load_workbook(io.BytesIO(xlsx.content)).active
        assert sheet["A1"].value == "Date" and sheet.max_row == 3

        rows = session_client.get(url, {"file": "json", "q": "build the"}).data
        assert rows["columns"][0] == "Date" and len(rows["rows"]) == 1

    @pytest.mark.django_db
    def test_date_range_and_bad_input(self, workspace, create_user, session_client):
        self.entry(workspace, create_user, "Old", created_at=timezone.now() - timedelta(days=5))
        self.entry(workspace, create_user, "New")
        url = f"/api/workspaces/{workspace.slug}/activity-log/export/"
        today = timezone.localdate(timezone.now(), timezone.get_fixed_timezone(180)).isoformat()
        rows = session_client.get(url, {"file": "json", "from": today, "to": today}).data["rows"]
        assert [row[6] for row in rows] == ["New"]
        assert session_client.get(url, {"file": "doc"}).status_code == 400
        assert session_client.get(url, {"file": "csv", "from": "yesterday"}).status_code == 400

    @pytest.mark.django_db
    def test_members_cannot_export(self, workspace):
        uid = uuid4().hex[:8]
        member = User.objects.create(email=f"x-{uid}@example.com", username=f"x_{uid}")
        WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
        response = client_for(member).get(f"/api/workspaces/{workspace.slug}/activity-log/export/", {"file": "csv"})
        assert response.status_code == 403


@pytest.mark.contract
class TestReadableChanges:
    """Every kind of recorded value reads as words, in the day view and the export."""

    entry = TestExport.entry

    @pytest.mark.django_db
    def test_every_kind_of_value(self, workspace, project, create_user, session_client):
        from plane.db.models import Cycle, Issue, Label, Module

        label = Label.objects.create(name="bug", project=project, workspace=workspace)
        cycle = Cycle.objects.create(name="Sprint 4", project=project, owned_by=create_user)
        module = Module.objects.create(name="Payments", project=project)
        state = State.objects.create(name="Todo", project=project, group="unstarted")
        parent = Issue.objects.create(name="Parent item", project=project, state=state)
        changes = [
            {"field": "description_html", "opaque": True},
            {"field": "assignee_ids", "value": [str(create_user.id)]},
            {"field": "label_ids", "value": [str(label.id)]},
            {"field": "cycle_id", "value": str(cycle.id)},
            {"field": "module_ids", "value": [str(module.id)]},
            {"field": "parent_id", "value": str(parent.id)},
            {"field": "project_id", "value": str(project.id)},
            {"field": "role", "value": 20},
            {"field": "is_archived", "value": True},
            {"field": "tags", "value": ["a", "b"]},
            {"field": "view_props", "value": {"x": 1}},
            {"field": "due_on_id", "value": "soon"},
        ]
        entry = self.entry(workspace, create_user, "WAL-2 Everything", changes)
        rows = session_client.get(f"/api/workspaces/{workspace.slug}/activity-log/export/", {"file": "json"}).data
        text = str(rows["rows"])
        for expected in ("changed", "bug", "Sprint 4", "Payments", "Parent item", "Wallet", "Yes", "a, b", "updated"):
            assert expected in text, expected
        assert "Due on: soon" in text
        day = timezone.localtime(entry.created_at, timezone.get_fixed_timezone(180)).date().isoformat()
        described = session_client.get(log_url(workspace), {"date": day}).data["entries"][0]["changes"]
        kinds = {change["field"]: change["kind"] for change in described}
        assert (
            kinds["description_html"] == "changed"
            and kinds["label_ids"] == "labels"
            and kinds["view_props"] == "object"
        )

    @pytest.mark.django_db
    def test_day_filters_and_bad_input(self, workspace, project, create_user, session_client):
        self.entry(workspace, create_user, "Kept")
        other = self.entry(workspace, None, "Someone else")
        WorkspaceActivityLog.objects.filter(pk=other.pk).update(action="create", resource_type="project")
        today = timezone.localdate(timezone.now(), timezone.get_fixed_timezone(180)).isoformat()
        url = log_url(workspace)

        def names(**params):
            entries = session_client.get(url, {"date": today, **params}).data["entries"]
            return [entry["resource_name"] for entry in entries]

        assert names(actor=str(create_user.id)) == ["Kept"]
        assert names(type="project") == ["Someone else"]
        assert names(action="update") == ["Kept"]
        assert names(q="someone") == ["Someone else"]
        assert len(names(offset="nope")) == 2
        assert session_client.get(url, {"date": "21-10-2026"}).status_code == 400
        # a time zone that doesn't exist falls back to the default
        User.objects.filter(pk=create_user.pk).update(user_timezone="Mars/Olympus")
        assert session_client.get(url).status_code == 200
