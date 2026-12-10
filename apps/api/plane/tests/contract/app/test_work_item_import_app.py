"""Importing work items from a spreadsheet: new ones only into the Backlog, updates by ID within the teamspace grid."""

import io
from datetime import date
from unittest import mock
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)
from plane.utils.permissions.work_items import PERMISSION_KEYS, PRESETS


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        # one task object: patching it in the import view patches it everywhere
        mock.patch("plane.app.views.issue.importer.issue_activity.delay") as activity,
        mock.patch("plane.app.views.issue.base.model_activity.delay"),
    ):
        yield activity


def make_member(workspace, prefix, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com",
        username=f"{prefix}_{uid}",
        first_name=prefix,
        display_name=f"{prefix}{uid}",
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def backlog(project):
    return State.objects.create(name="Backlog", project=project, group="backlog")


@pytest.fixture
def todo(project):
    return State.objects.create(name="Todo", project=project, group="unstarted", default=True)


def join(project, user, team, role=15):
    ProjectMember.objects.create(project=project, member=user, role=role)
    GlobalTeamMember.objects.create(workspace=project.workspace, team=team, member=user)
    return user


def team(workspace, name, **extra):
    permissions = {**PRESETS["full"], **extra}
    permissions.pop("fields", None)
    return GlobalTeam.objects.create(workspace=workspace, name=name, work_item_permissions=permissions)


def sheet(*rows, headings=("ID", "Title", "Description", "Priority", "Assignees", "Labels", "Start date", "Due date")):
    workbook = Workbook()
    ws = workbook.active
    ws.append(list(headings))
    for row in rows:
        ws.append(list(row))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return SimpleUploadedFile("items.xlsx", buffer.getvalue())


def base(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/work-items/import/"


def upload(client, project, file, step=""):
    return client.post(base(project) + step, {"file": file}, format="multipart")


@pytest.mark.contract
class TestNewWorkItems:
    @pytest.mark.django_db
    def test_new_rows_go_to_the_backlog_and_nowhere_else(self, session_client, project, backlog, todo, create_user):
        label = Label.objects.create(name="Bug", project=project, workspace=project.workspace)
        response = upload(
            session_client,
            project,
            sheet(
                ["", "Sign-in page", "Build it\nwith tests", "High", create_user.email, "bug", date(2026, 12, 1), ""],
                ["", "Payments", "", "", "", "", "", "2026-12-20"],
            ),
        )
        assert response.status_code == 201, response.data
        assert len(response.data["created"]) == 2
        items = Issue.objects.filter(project=project).order_by("sequence_id")
        assert [i.name for i in items] == ["Sign-in page", "Payments"]
        assert {i.state_id for i in items} == {backlog.id}
        first = items[0]
        assert first.priority == "high"
        assert first.start_date == date(2026, 12, 1)
        assert "<p>with tests</p>" in first.description_html
        assert IssueAssignee.objects.filter(issue=first, assignee=create_user).exists()
        assert IssueLabel.objects.filter(issue=first, label=label).exists()
        assert items[1].target_date == date(2026, 12, 20)

    @pytest.mark.django_db
    def test_a_state_column_is_ignored(self, session_client, project, backlog, todo):
        file = sheet(["Sign-in", "Todo"], headings=("Title", "State"))
        preview = upload(session_client, project, file, "preview/")
        assert preview.status_code == 200
        assert preview.data["ignored_columns"] == ["State"]
        assert preview.data["backlog"] == "Backlog"
        upload(session_client, project, sheet(["Sign-in", "Todo"], headings=("Title", "State")))
        assert Issue.objects.get(project=project, name="Sign-in").state_id == backlog.id

    @pytest.mark.django_db
    def test_the_preview_saves_nothing_and_lists_problems(self, session_client, project, backlog):
        response = upload(
            session_client,
            project,
            sheet(["", "", "no title"], ["", "Bad", "", "Huge"], ["", "Ok", "", "", "nobody@x.com", "nope"]),
            "preview/",
        )
        assert response.status_code == 200
        rows = response.data["rows"]
        assert [r["action"] for r in rows] == ["error", "error", "create"]
        assert "needs a title" in rows[0]["errors"][0]
        assert rows[2]["warnings"]
        assert response.data["counts"]["create"] == 1
        assert not Issue.objects.filter(project=project).exists()

    @pytest.mark.django_db
    def test_rows_with_problems_are_left_out(self, session_client, project, backlog):
        response = upload(session_client, project, sheet(["", "Good"], ["", "Bad", "", "Huge"]))
        assert response.status_code == 201
        assert response.data["skipped"] == 1
        assert list(Issue.objects.filter(project=project).values_list("name", flat=True)) == ["Good"]

    @pytest.mark.django_db
    def test_no_backlog_state_means_no_new_items(self, session_client, project, todo):
        response = upload(session_client, project, sheet(["", "Orphan"]))
        assert response.status_code == 400
        assert not Issue.objects.filter(project=project).exists()

    @pytest.mark.django_db
    def test_csv_works_too(self, session_client, project, backlog):
        file = SimpleUploadedFile("items.csv", "Title,Priority\nFrom CSV,Low\n".encode())
        assert upload(session_client, project, file).status_code == 201
        assert Issue.objects.get(project=project, name="From CSV").priority == "low"


@pytest.mark.contract
class TestUpdatesById:
    @pytest.mark.django_db
    def test_only_filled_and_different_cells_change(
        self, session_client, project, backlog, todo, no_background_tasks, django_capture_on_commit_callbacks
    ):
        item = Issue.objects.create(
            name="Old", project=project, workspace=project.workspace, state=todo, priority="low"
        )
        with django_capture_on_commit_callbacks(execute=True):
            response = upload(session_client, project, sheet([f"WAL-{item.sequence_id}", "New name", "", "", "", ""]))
        assert response.status_code == 201, response.data
        assert response.data["updated"][0]["key"] == f"WAL-{item.sequence_id}"
        item.refresh_from_db()
        assert item.name == "New name"
        assert item.priority == "low"  # empty cell: left as it is
        assert item.state_id == todo.id  # an import never moves a work item
        assert no_background_tasks.call_args.kwargs["type"] == "issue.activity.updated"

    @pytest.mark.django_db
    def test_same_values_are_unchanged(self, session_client, project, todo):
        item = Issue.objects.create(name="Same", project=project, workspace=project.workspace, state=todo)
        response = upload(session_client, project, sheet([str(item.sequence_id), "Same"]), "preview/")
        assert response.data["rows"][0]["action"] == "unchanged"

    @pytest.mark.django_db
    def test_an_unknown_id_is_an_error(self, session_client, project, backlog):
        response = upload(session_client, project, sheet(["WAL-999", "Ghost"]), "preview/")
        assert response.data["rows"][0]["action"] == "error"


@pytest.mark.contract
class TestTeamspacePermissions:
    @pytest.mark.django_db
    def test_import_is_off_unless_the_teamspace_turns_it_on(self, workspace, project, backlog):
        writers = team(workspace, "Writers")
        writer = join(project, make_member(workspace, "writer"), writers)
        response = upload(client_for(writer), project, sheet(["", "Mine"]))
        assert response.status_code == 400
        assert not Issue.objects.filter(project=project).exists()

        GlobalTeam.objects.filter(pk=writers.pk).update(
            work_item_permissions={**{k: v for k, v in PRESETS["full"].items() if k != "fields"}, "import_create": True}
        )
        assert upload(client_for(writer), project, sheet(["", "Mine"])).status_code == 201
        assert Issue.objects.get(project=project, name="Mine").state_id == backlog.id

    @pytest.mark.django_db
    def test_updates_need_import_updates_for_whose_item_it_is(self, workspace, project, todo, create_user):
        writers = team(workspace, "Writers", import_create=True, import_edit_own=True)
        writer = join(project, make_member(workspace, "writer"), writers)
        theirs = Issue.objects.create(name="Theirs", project=project, workspace=project.workspace, state=todo)
        Issue.objects.filter(pk=theirs.pk).update(created_by=create_user)
        mine = Issue.objects.create(name="Mine", project=project, workspace=project.workspace, state=todo)
        Issue.objects.filter(pk=mine.pk).update(created_by=writer)

        rows = upload(
            client_for(writer),
            project,
            sheet([f"WAL-{theirs.sequence_id}", "Theirs edited"], [f"WAL-{mine.sequence_id}", "Mine edited"]),
            "preview/",
        ).data["rows"]
        assert rows[0]["action"] == "error" and "update this work item by import" in rows[0]["errors"][0]
        assert rows[1]["action"] == "update"

    @pytest.mark.django_db
    def test_updates_still_need_the_field_boxes(self, workspace, project, todo):
        movers = team(workspace, "Movers", import_edit_own=True, edit_own=False, edit_others=False)
        mover = join(project, make_member(workspace, "mover"), movers)
        mine = Issue.objects.create(name="Mine", project=project, workspace=project.workspace, state=todo)
        Issue.objects.filter(pk=mine.pk).update(created_by=mover)
        rows = upload(client_for(mover), project, sheet([f"WAL-{mine.sequence_id}", "Renamed"]), "preview/").data[
            "rows"
        ]
        assert rows[0]["action"] == "error"

    @pytest.mark.django_db
    def test_the_new_boxes_are_off_in_every_preset(self):
        for preset in PRESETS.values():
            assert not preset["import_create"] and not preset["import_edit_own"] and not preset["import_edit_others"]
        assert {"import_create", "import_edit_own", "import_edit_others"} <= set(PERMISSION_KEYS)


@pytest.mark.contract
class TestTemplate:
    @pytest.mark.django_db
    def test_template_and_the_projects_items(self, session_client, project, todo):
        Issue.objects.create(name="Listed", project=project, workspace=project.workspace, state=todo)
        empty = session_client.get(base(project) + "template/")
        assert empty.status_code == 200
        headings = [c.value for c in next(load_workbook(io.BytesIO(empty.content)).active.iter_rows(max_row=1))]
        assert headings[:2] == ["ID", "Title"]
        filled = session_client.get(base(project) + "template/?items=1")
        rows = list(load_workbook(io.BytesIO(filled.content)).active.iter_rows(min_row=2, values_only=True))
        assert rows[0][1] == "Listed" and rows[0][0].startswith("WAL-")
