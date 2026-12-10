"""Contract tests for QA test management (docs/features/qa-dashboard): cases, runs, results, evidence, import."""

import io
import json
from unittest import mock
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook
from rest_framework import status
from rest_framework.test import APIClient
from django.utils import timezone

from plane.qa.config import ensure_trackers
from plane.db.models import (
    GlobalTeam,
    Issue,
    Module,
    Project,
    ProjectMember,
    ProjectTeam,
    QaEvidence,
    QaProjectSettings,
    QaResult,
    QaSection,
    QaService,
    QaTestCase,
    QaTestResult,
    QaTestRun,
    User,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def quiet_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.time_tracking_signals.enqueue"),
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


def make_project(workspace, owner, identifier, qa=True):
    project = Project.objects.create(
        name=f"Project {identifier}", identifier=identifier, workspace=workspace, created_by=owner, qa_view=qa
    )
    ProjectMember.objects.create(project=project, member=owner, role=20, is_active=True)
    if qa:
        # the project uses the workspace's QA tracker
        settings = QaProjectSettings.objects.create(project=project)
        settings.trackers.add(qa_tracker(project))
    return project


def qa_tracker(project):
    """The workspace's QA tracker (the one with test cases)."""
    return next(t for t in ensure_trackers(project.workspace_id) if t.key == "qa")


@pytest.fixture
def project(db, workspace, create_user):
    return make_project(workspace, create_user, "QAP")


@pytest.fixture
def members(db, workspace, project):
    result = {}
    for key, role in [("qa", 15), ("qa2", 15), ("guest", 5)]:
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
        result[key] = user
    return result


def qa_url(workspace, project, suffix=""):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/qa/{suffix}"


def ws_url(workspace, suffix=""):
    """The workspace's QA settings and lists, the same for all its projects."""
    return f"/api/workspaces/{workspace.slug}/qa/{suffix}"


def make_module(project, name="BPS"):
    """A project module (the Modules tab), which QA works in."""
    return Module.objects.filter(project=project, name=name).first() or Module.objects.create(
        project=project, name=name, description=""
    )


def make_service(project, name="Onboarding", order=1000, module=None):
    module = module or make_module(project)
    return QaService.objects.create(
        project=project, module=module, tracker=qa_tracker(project), name=name, sort_order=order
    )


def make_case(service, number, **kwargs):
    return QaTestCase.objects.create(
        project=service.project, service=service, number=number, title=kwargs.pop("title", f"Case {number}"), **kwargs
    )


@pytest.mark.contract
class TestQaSwitch:
    @pytest.mark.django_db
    def test_every_qa_route_is_refused_when_qa_is_off(self, session_client, workspace, create_user):
        project = make_project(workspace, create_user, "OFF", qa=False)
        for suffix in ["settings/", "services/", "cases/", "runs/"]:
            response = session_client.get(qa_url(workspace, project, suffix))
            assert response.status_code == status.HTTP_403_FORBIDDEN, suffix
        response = session_client.post(
            qa_url(workspace, project, "services/"), {"name": "X", "module_id": str(uuid4())}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not QaService.objects.filter(project=project).exists()

    @pytest.mark.django_db
    def test_guests_and_outsiders_are_refused(self, workspace, project, members):
        assert client_for(members["guest"]).get(qa_url(workspace, project, "cases/")).status_code == 403
        outsider = make_user("out")
        assert client_for(outsider).get(qa_url(workspace, project, "cases/")).status_code in (403, 404)

    @pytest.mark.django_db
    def test_project_exposes_the_switch(self, session_client, workspace, project):
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/", {"qa_view": False}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        project.refresh_from_db()
        assert project.qa_view is False


@pytest.mark.contract
class TestServicesAndCases:
    @pytest.mark.django_db
    def test_case_numbers_count_up_per_service(self, workspace, project, members):
        client = client_for(members["qa"])
        module = str(make_module(project).id)
        a = client.post(
            qa_url(workspace, project, "services/"), {"name": "Unlink  Device", "module_id": module}, format="json"
        )
        b = client.post(
            qa_url(workspace, project, "services/"), {"name": "Reset Pin", "module_id": module}, format="json"
        )
        assert a.status_code == b.status_code == 201
        assert a.data["name"] == "Unlink Device"
        dup = client.post(
            qa_url(workspace, project, "services/"), {"name": "unlink device", "module_id": module}, format="json"
        )
        assert dup.status_code == 400

        keys = []
        for service in (a.data, a.data, b.data):
            response = client.post(
                qa_url(workspace, project, "cases/"),
                {"service_id": service["id"], "title": "Search by phone", "category": "major"},
                format="json",
            )
            assert response.status_code == 201
            keys.append(response.data["key"])
        assert keys == ["TC-1", "TC-2", "TC-1"]

    @pytest.mark.django_db
    def test_a_deleted_case_number_is_not_reused(self, session_client, workspace, project):
        service = make_service(project)
        make_case(service, 1)
        make_case(service, 2).delete()
        response = session_client.post(
            qa_url(workspace, project, "cases/"), {"service_id": str(service.id), "title": "New"}, format="json"
        )
        assert response.data["number"] == 3

    @pytest.mark.django_db
    def test_cases_of_another_project_are_not_found(self, session_client, workspace, project, create_user):
        other = make_project(workspace, create_user, "OTH")
        foreign = make_case(make_service(other), 1)
        response = session_client.get(qa_url(workspace, project, f"cases/{foreign.id}/"))
        assert response.status_code == 404
        response = session_client.patch(
            qa_url(workspace, project, f"cases/{foreign.id}/"), {"title": "hijack"}, format="json"
        )
        assert response.status_code == 404
        foreign.refresh_from_db()
        assert foreign.title == "Case 1"

    @pytest.mark.django_db
    def test_section_must_belong_to_the_service(self, session_client, workspace, project):
        a, b = make_service(project, "A"), make_service(project, "B")
        section = QaSection.objects.create(project=project, service=b, name="Search")
        response = session_client.post(
            qa_url(workspace, project, "cases/"),
            {"service_id": str(a.id), "section_id": str(section.id), "title": "X"},
            format="json",
        )
        assert response.status_code == 400

    @pytest.mark.django_db
    def test_search_matches_key_and_title(self, session_client, workspace, project):
        service = make_service(project)
        make_case(service, 7, title="Search by account number")
        make_case(service, 8, title="Unlink device")
        by_key = session_client.get(qa_url(workspace, project, "cases/?search=TC-7"))
        by_title = session_client.get(qa_url(workspace, project, "cases/?search=unlink"))
        assert [c["number"] for c in by_key.data] == [7]
        assert [c["number"] for c in by_title.data] == [8]


@pytest.mark.contract
class TestRuns:
    def _create_run(self, client, workspace, project, services, **extra):
        first = QaService.objects.filter(pk=services[0]["service_id"]).first()
        module_id = extra.pop("module_id", str(first.module_id) if first else str(uuid4()))
        payload = {"name": extra.pop("name", "Regression 6"), "module_id": module_id, "services": services, **extra}
        return client.post(qa_url(workspace, project, "runs/"), payload, format="json")

    @pytest.mark.django_db
    def test_run_takes_every_case_and_counts(self, workspace, project, members):
        service = make_service(project)
        cases = [make_case(service, n) for n in range(1, 6)]
        client = client_for(members["qa"])
        response = self._create_run(
            client, workspace, project, [{"service_id": str(service.id), "assigned_qa_id": str(members["qa"].id)}]
        )
        assert response.status_code == 201
        run_id = response.data["id"]
        assert response.data["status"] == "active"
        assert response.data["counts"]["total"] == 5
        assert response.data["qa_ids"] == [str(members["qa"].id)]

        values = ["passed", "passed_remark", "failed", "blocked_n", "na"]
        for case, value in zip(cases, values):
            r = client.patch(
                qa_url(workspace, project, f"runs/{run_id}/results/{case.id}/"), {"result": value}, format="json"
            )
            assert r.status_code == 200
            assert r.data["executed_by_id"] == str(members["qa"].id)
        summary = client.get(qa_url(workspace, project, f"runs/{run_id}/summary/")).data
        totals = summary["totals"]
        assert (totals["total"], totals["executed"], totals["passed"], totals["failed"], totals["blocked"]) == (
            5,
            4,
            2,
            1,
            1,
        )
        assert totals["not_applicable"] == 1
        assert totals["blocked_reasons"]["blocked_n"] == 1
        assert totals["pass_rate"] == 50.0
        assert summary["attention"]["failed_without_bug"] == 1
        assert summary["services"][0]["name"] == "Onboarding"

        failed = client.get(qa_url(workspace, project, f"runs/{run_id}/results/?result=failed")).data
        assert [r["case"]["key"] for r in failed] == ["TC-3"]
        mine = client.get(qa_url(workspace, project, f"runs/{run_id}/results/?qa=me")).data
        assert len(mine) == 5

    @pytest.mark.django_db
    def test_not_passed_and_smoke_scopes(self, session_client, workspace, project):
        service = make_service(project)
        c1, c2, c3 = make_case(service, 1, is_smoke=True), make_case(service, 2), make_case(service, 3)
        first = self._create_run(session_client, workspace, project, [{"service_id": str(service.id)}]).data
        run = QaTestRun.objects.get(pk=first["id"])
        QaTestResult.objects.filter(run=run, case=c1).update(result=QaResult.PASSED)
        QaTestResult.objects.filter(run=run, case=c2).update(result=QaResult.FAILED)

        retest = self._create_run(
            session_client,
            workspace,
            project,
            [{"service_id": str(service.id)}],
            name="Regression 7",
            scope="not_passed",
            source_run_id=first["id"],
        )
        assert retest.status_code == 201
        assert set(QaTestResult.objects.filter(run_id=retest.data["id"]).values_list("case_id", flat=True)) == {
            c2.id,
            c3.id,
        }
        smoke = self._create_run(
            session_client, workspace, project, [{"service_id": str(service.id)}], name="Smoke 12", scope="smoke"
        )
        assert smoke.data["counts"]["total"] == 1
        # results of the first run are untouched by the new runs
        assert QaTestResult.objects.get(run=run, case=c1).result == QaResult.PASSED

    @pytest.mark.django_db
    def test_not_passed_needs_a_source_run(self, session_client, workspace, project):
        service = make_service(project)
        response = self._create_run(
            session_client, workspace, project, [{"service_id": str(service.id)}], scope="not_passed"
        )
        assert response.status_code == 400

    @pytest.mark.django_db
    def test_run_refuses_foreign_services_and_non_member_qa(self, session_client, workspace, project, create_user):
        foreign = make_service(make_project(workspace, create_user, "OTH"))
        own_module = str(make_module(project).id)
        response = self._create_run(
            session_client, workspace, project, [{"service_id": str(foreign.id)}], module_id=own_module
        )
        assert response.status_code == 400
        mine = make_service(project)
        stranger = make_user("stranger")
        response = self._create_run(
            session_client, workspace, project, [{"service_id": str(mine.id), "assigned_qa_id": str(stranger.id)}]
        )
        assert response.status_code == 400
        assert not QaTestRun.objects.filter(project=project).exists()

    @pytest.mark.django_db
    def test_new_case_joins_open_runs_of_its_service(self, session_client, workspace, project):
        service = make_service(project)
        make_case(service, 1)
        active = self._create_run(session_client, workspace, project, [{"service_id": str(service.id)}]).data
        closed = self._create_run(
            session_client, workspace, project, [{"service_id": str(service.id)}], name="Old"
        ).data
        session_client.patch(qa_url(workspace, project, f"runs/{closed['id']}/"), {"status": "closed"}, format="json")
        session_client.post(
            qa_url(workspace, project, "cases/"), {"service_id": str(service.id), "title": "New"}, format="json"
        )
        assert QaTestResult.objects.filter(run_id=active["id"]).count() == 2
        assert QaTestResult.objects.filter(run_id=closed["id"]).count() == 1

    @pytest.mark.django_db
    def test_closed_run_is_read_only(self, workspace, project, members):
        service = make_service(project)
        case = make_case(service, 1)
        client = client_for(members["qa"])
        run = self._create_run(client, workspace, project, [{"service_id": str(service.id)}]).data
        closed = client.patch(qa_url(workspace, project, f"runs/{run['id']}/"), {"status": "closed"}, format="json")
        assert closed.status_code == 200 and closed.data["closed_at"] is not None
        response = client.patch(
            qa_url(workspace, project, f"runs/{run['id']}/results/{case.id}/"), {"result": "failed"}, format="json"
        )
        assert response.status_code == 400
        # a member cannot reopen it, and the case cannot be deleted while closed results hold it
        reopen = client.patch(qa_url(workspace, project, f"runs/{run['id']}/"), {"status": "active"}, format="json")
        assert reopen.status_code == 403
        assert client.delete(qa_url(workspace, project, f"cases/{case.id}/")).status_code == 400

    @pytest.mark.django_db
    def test_first_result_starts_a_planned_run(self, session_client, workspace, project):
        service = make_service(project)
        case = make_case(service, 1)
        run = self._create_run(session_client, workspace, project, [{"service_id": str(service.id)}], start=False).data
        assert run["status"] == "planned"
        session_client.patch(
            qa_url(workspace, project, f"runs/{run['id']}/results/{case.id}/"), {"result": "passed"}, format="json"
        )
        assert QaTestRun.objects.get(pk=run["id"]).status == "active"

    @pytest.mark.django_db
    def test_only_admins_delete_runs(self, session_client, workspace, project, members):
        service = make_service(project)
        make_case(service, 1)
        run = self._create_run(session_client, workspace, project, [{"service_id": str(service.id)}]).data
        assert client_for(members["qa"]).delete(qa_url(workspace, project, f"runs/{run['id']}/")).status_code == 403
        assert session_client.delete(qa_url(workspace, project, f"runs/{run['id']}/")).status_code == 204
        assert not QaTestResult.objects.filter(run_id=run["id"]).exists()


@pytest.mark.contract
class TestEvidence:
    @pytest.mark.django_db
    def test_jam_links_only(self, session_client, workspace, project):
        service = make_service(project)
        case = make_case(service, 1)
        run = QaTestRun.objects.create(
            project=project, module=service.module, tracker=service.tracker, name="R1", status="active"
        )
        QaTestResult.objects.create(project=project, run=run, case=case, result=QaResult.FAILED)
        url = qa_url(workspace, project, f"runs/{run.id}/results/{case.id}/evidence/")
        # any https video link (Jam, Loom ...); not a plain http one
        bad = session_client.post(url, {"url": "http://example.com/c/abc"}, format="json")
        assert bad.status_code == 400
        loom = session_client.post(url, {"url": "https://www.loom.com/share/abc"}, format="json")
        assert loom.status_code == 201
        session_client.delete(f"{url}{loom.data['id']}/")
        good = session_client.post(url, {"url": "https://jam.dev/c/3f2a-91bc"}, format="json")
        assert good.status_code == 201 and good.data["kind"] == "jam"
        listing = session_client.get(qa_url(workspace, project, f"runs/{run.id}/results/?result=failed")).data
        assert listing[0]["evidence_count"] == 1
        deleted = session_client.delete(f"{url}{good.data['id']}/")
        assert deleted.status_code == 204
        assert not QaEvidence.objects.filter(test_result__run=run).exists()

    @pytest.mark.django_db
    def test_jam_can_be_turned_off(self, session_client, workspace, project):
        service = make_service(project)
        case = make_case(service, 1)
        run = QaTestRun.objects.create(
            project=project, module=service.module, tracker=service.tracker, name="R1", status="active"
        )
        QaTestResult.objects.create(project=project, run=run, case=case)
        session_client.patch(ws_url(workspace, "settings/"), {"evidence_jam_enabled": False}, format="json")
        response = session_client.post(
            qa_url(workspace, project, f"runs/{run.id}/results/{case.id}/evidence/"),
            {"url": "https://jam.dev/c/abc"},
            format="json",
        )
        assert response.status_code == 400


@pytest.mark.contract
class TestSettings:
    @pytest.mark.django_db
    def test_defaults_and_admin_only_changes(self, session_client, workspace, project, members):
        # a project reads its own prefix with its workspace's rules
        settings = session_client.get(qa_url(workspace, project, "settings/")).data
        assert settings["bug_time_tracking"] is False
        assert settings["case_id_prefix"] == "TC-"
        assert settings["required_bug_fields"] == ["priority"]
        member = client_for(members["qa"]).patch(
            qa_url(workspace, project, "settings/"), {"case_id_prefix": "X-"}, format="json"
        )
        assert member.status_code == 403
        admin = session_client.patch(
            qa_url(workspace, project, "settings/"),
            {"bug_time_tracking": True, "case_id_prefix": "BPS-"},
            format="json",
        )
        # the project only changes its prefix; the rules are the workspace's
        assert admin.status_code == 200
        assert admin.data["case_id_prefix"] == "BPS-" and admin.data["bug_time_tracking"] is False
        bad = session_client.patch(qa_url(workspace, project, "settings/"), {"case_id_prefix": "<b>"}, format="json")
        assert bad.status_code == 400

    @pytest.mark.django_db
    def test_workspace_rules_apply_to_every_project(self, session_client, workspace, project, members, create_user):
        assert client_for(members["qa"]).get(ws_url(workspace, "settings/")).status_code == 200
        refused = client_for(members["qa"]).patch(
            ws_url(workspace, "settings/"), {"bug_time_tracking": True}, format="json"
        )
        assert refused.status_code == 403
        changed = session_client.patch(
            ws_url(workspace, "settings/"), {"bug_time_tracking": True, "required_bug_fields": ["steps"]}, format="json"
        )
        assert changed.status_code == 200 and changed.data["required_bug_fields"] == ["priority", "steps"]
        other = make_project(workspace, create_user, "QAO")
        for each in (project, other):
            settings = session_client.get(qa_url(workspace, each, "settings/")).data
            assert settings["bug_time_tracking"] is True and settings["required_bug_fields"] == ["priority", "steps"]
        # the environment list: trimmed, no blanks or repeats
        assert changed.data["environments"] == ["Dev", "QA", "UAT", "Staging", "Production"]
        envs = session_client.patch(
            ws_url(workspace, "settings/"), {"environments": [" UAT ", "uat", "", "Pre-prod"]}, format="json"
        )
        assert envs.status_code == 200 and envs.data["environments"] == ["UAT", "Pre-prod"]
        # environment can be required on bugs
        required = session_client.patch(
            ws_url(workspace, "settings/"), {"required_bug_fields": ["environment"]}, format="json"
        )
        assert required.data["required_bug_fields"] == ["environment", "priority"]
        # guests and outsiders read nothing
        assert client_for(members["guest"]).get(ws_url(workspace, "result-values/")).status_code == 403
        assert client_for(make_user("outsider")).get(ws_url(workspace, "defect-statuses/")).status_code == 403


def workbook_bytes():
    """A small workbook in the ELST template layout: summary card rows 1-9, header row 10, cases from row 11."""
    wb = Workbook()
    wb.active.title = "Instructions"
    tracker = wb.create_sheet("Overall_Tracker")
    tracker.append(["S/N", "Service Name", "Total Test Case", "Assigned QA"])
    tracker.append([1, "Unlink_Device", 4, "Epherem"])
    sheet = wb.create_sheet("Unlink_Device")
    sheet["B2"], sheet["C2"] = "Total Test Cases", 4
    sheet["B4"], sheet["C4"] = "Blocked Test Cases", 9
    headers = [
        "Test ID", "Title", "Description", "Category", "Automation", "Precondition",
        "Steps to Reproduce", "Expected Result", "Test Result", "Remark",
    ]  # fmt: skip
    for col, text in enumerate(headers, start=1):
        sheet.cell(row=10, column=col, value=text)
    rows = [
        [None, "Search"],
        [1.0, "Search by phone", "d", "Major", "Yes", "p", "1. Enter", "Found", "Passed", ""],
        [2, "Search by account", "", "Critical", "No", "", "", "", "Failed", "OTP missing"],
        [2, "Duplicate id", "", "", "", "", "", "", "Blocked/T", "no data"],
        ["#REF!", "Broken row", "", "", "", "", "", "", "Passed", ""],
        [None, "Unlink"],
        [3, "Unlink device", "", "Minor", "", "", "", "", "Typo result", ""],
    ]
    for offset, row in enumerate(rows):
        for col, value in enumerate(row, start=1):
            sheet.cell(row=11 + offset, column=col, value=value)
    wb.create_sheet("_Lists")
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def upload(content=None, name="Choice MFI BPS Testcases.xlsx"):
    return SimpleUploadedFile(
        name,
        content if content is not None else workbook_bytes(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@pytest.mark.contract
class TestImport:
    @pytest.mark.django_db
    def test_preview_reports_and_saves_nothing(self, session_client, workspace, project):
        response = session_client.post(
            qa_url(workspace, project, "import/preview/"), {"file": upload()}, format="multipart"
        )
        assert response.status_code == 200, response.data
        service = response.data["services"][0]
        assert service["tab"] == "Unlink_Device" and service["name"] == "Unlink Device"
        assert service["cases"] == 4 and service["sections"] == 2
        warnings = " ".join(service["warnings"])
        assert "Test ID 2 is used twice" in warnings
        assert "1 rows skipped" in warnings
        assert '"Typo result"' in warnings
        assert "The summary says 9 blocked; the rows say 1" in warnings
        assert response.data["qa_names"] == [{"name": "Epherem", "cases": 4}]
        assert set(response.data["skipped_tabs"]) == {"Instructions", "Overall_Tracker", "_Lists"}
        assert not QaService.objects.filter(project=project).exists()

    @pytest.mark.django_db
    def test_import_with_results_then_reimport_without_duplicates(self, session_client, workspace, project, members):
        options = {
            "module_id": str(make_module(project).id),
            "run_name": "Regression 6",
            "qa_users": {"Epherem": str(members["qa"].id)},
        }
        response = session_client.post(
            qa_url(workspace, project, "import/"),
            {"file": upload(), "options": json.dumps(options)},
            format="multipart",
        )
        assert response.status_code == 201, response.data
        assert response.data["cases_created"] == 4 and response.data["results"] == 3
        service = QaService.objects.get(project=project)
        cases = {c.number: c for c in QaTestCase.objects.filter(service=service)}
        assert sorted(cases) == [1, 2, 3, 4]
        assert cases[1].category == "major" and cases[1].automation is True
        assert cases[1].section.name == "Search" and cases[3].section.name == "Unlink"
        run = QaTestRun.objects.get(project=project, name="Regression 6")
        results = {r.case.number: r for r in QaTestResult.objects.filter(run=run).select_related("case")}
        assert results[2].result == QaResult.FAILED and results[2].remark == "OTP missing"
        assert results[4].result == QaResult.BLOCKED_TEST_DATA
        assert results[3].result == QaResult.NOT_EXECUTED and "Typo result" in results[3].remark
        assert all(r.assigned_qa_id == members["qa"].id for r in results.values())

        again = session_client.post(
            qa_url(workspace, project, "import/"),
            {"file": upload(), "options": json.dumps({"module_id": str(service.module_id)})},
            format="multipart",
        )
        assert again.status_code == 201
        assert again.data["cases_created"] == 0 and again.data["cases_updated"] == 4
        assert QaTestCase.objects.filter(service=service).count() == 4
        assert QaService.objects.filter(project=project).count() == 1

    @pytest.mark.django_db
    def test_import_is_admin_only_and_rejects_bad_files(self, session_client, workspace, project, members):
        member = client_for(members["qa"]).post(
            qa_url(workspace, project, "import/preview/"), {"file": upload()}, format="multipart"
        )
        assert member.status_code == 403
        not_excel = session_client.post(
            qa_url(workspace, project, "import/preview/"), {"file": upload(b"hello", "cases.xlsx")}, format="multipart"
        )
        assert not_excel.status_code == 400
        csv = session_client.post(
            qa_url(workspace, project, "import/preview/"), {"file": upload(b"a,b", "cases.csv")}, format="multipart"
        )
        assert csv.status_code == 400

    @pytest.mark.django_db
    def test_run_name_must_be_new(self, session_client, workspace, project):
        module = make_module(project)
        QaTestRun.objects.create(project=project, module=module, tracker=qa_tracker(project), name="Regression 6")
        response = session_client.post(
            qa_url(workspace, project, "import/"),
            {"file": upload(), "options": json.dumps({"module_id": str(module.id), "run_name": "regression 6"})},
            format="multipart",
        )
        assert response.status_code == 400
        assert not QaService.objects.filter(project=project).exists()


@pytest.mark.contract
class TestTemplateAndExport:
    @pytest.mark.django_db
    def test_template_is_a_workbook_the_import_reads(self, workspace, project, members):
        response = client_for(members["qa"]).get(qa_url(workspace, project, "import/template/"))
        assert response.status_code == 200
        assert response["Content-Type"].startswith("application/vnd.openxmlformats")
        assert "attachment" in response["Content-Disposition"]
        from plane.qa.importer import parse_workbook

        parsed = parse_workbook(io.BytesIO(response.content))
        # the Sample tab is an example and is skipped; the empty New Service tab is found by its header
        assert "Sample" in parsed.skipped_tabs and "Instructions" in parsed.skipped_tabs
        assert [t.tab for t in parsed.tabs] == ["New Service"]
        assert parsed.tabs[0].cases == []

    @pytest.mark.django_db
    def test_export_round_trips_through_the_import(self, session_client, workspace, project, members, create_user):
        options = {
            "module_id": str(make_module(project).id),
            "run_name": "Regression 6",
            "qa_users": {"Epherem": str(members["qa"].id)},
        }
        session_client.post(
            qa_url(workspace, project, "import/"),
            {"file": upload(), "options": json.dumps(options)},
            format="multipart",
        )
        QaTestCase.objects.filter(project=project, number=1).update(is_smoke=True)
        run = QaTestRun.objects.get(project=project, name="Regression 6")

        response = session_client.get(qa_url(workspace, project, f"export/?run={run.id}"))
        assert response.status_code == 200
        assert "Regression 6" in response["Content-Disposition"]

        other = make_project(workspace, create_user, "EXP")
        imported = session_client.post(
            qa_url(workspace, other, "import/"),
            {
                "file": upload(response.content, "export.xlsx"),
                "options": json.dumps(
                    {
                        "module_id": str(make_module(other).id),
                        "run_name": "Copy",
                        "qa_users": {members["qa"].first_name: str(create_user.id)},
                    }
                ),
            },
            format="multipart",
        )
        assert imported.status_code == 201, imported.data
        source = {c.number: c for c in QaTestCase.objects.filter(project=project).select_related("section")}
        copied = {c.number: c for c in QaTestCase.objects.filter(project=other).select_related("section")}
        assert sorted(copied) == sorted(source)
        for number, case in source.items():
            assert (copied[number].title, copied[number].category, copied[number].is_smoke) == (
                case.title,
                case.category,
                case.is_smoke,
            )
            assert (copied[number].section.name if copied[number].section else None) == (
                case.section.name if case.section else None
            )
        source_results = {
            r.case.number: (r.result, r.remark) for r in QaTestResult.objects.filter(run=run).select_related("case")
        }
        copy_run = QaTestRun.objects.get(project=other, name="Copy")
        copied_results = {
            r.case.number: (r.result, r.remark)
            for r in QaTestResult.objects.filter(run=copy_run).select_related("case")
        }
        assert copied_results == source_results
        assert QaService.objects.get(project=other).name == "Unlink Device"

    @pytest.mark.django_db
    def test_export_without_a_run_has_no_results(self, session_client, workspace, project):
        service = make_service(project)
        make_case(service, 1, title="Only the case")
        response = session_client.get(qa_url(workspace, project, "export/"))
        assert response.status_code == 200
        from plane.qa.importer import parse_workbook

        parsed = parse_workbook(io.BytesIO(response.content))
        assert [(c.number, c.title, c.result) for c in parsed.tabs[0].cases] == [(1, "Only the case", "not_executed")]

    @pytest.mark.django_db
    def test_downloads_are_refused_when_qa_is_off_and_to_guests(self, workspace, create_user, members, project):
        off = make_project(workspace, create_user, "NOQ", qa=False)
        client = APIClient()
        client.force_authenticate(user=create_user)
        assert client.get(qa_url(workspace, off, "import/template/")).status_code == 403
        assert client.get(qa_url(workspace, off, "export/")).status_code == 403
        assert client_for(members["guest"]).get(qa_url(workspace, project, "export/")).status_code == 403


@pytest.mark.contract
class TestModules:
    @pytest.mark.django_db
    def test_qa_lists_the_project_modules_and_cannot_create_them(self, session_client, workspace, project):
        bps, cps = make_module(project, "BPS"), make_module(project, "CPS")
        Module.objects.create(project=project, name="Old", description="", archived_at=timezone.now())
        make_case(make_service(project, module=bps), 1)
        make_service(project, module=cps)
        listing = session_client.get(qa_url(workspace, project, "modules/")).data
        assert [(m["name"], m["service_count"], m["case_count"]) for m in listing] == [("BPS", 1, 1), ("CPS", 1, 0)]
        # modules are made in the Modules tab only
        assert (
            session_client.post(qa_url(workspace, project, "modules/"), {"name": "New"}, format="json").status_code
            == 405
        )
        # the same service and run names may be used once in each module
        for module in (bps, cps):
            r = session_client.post(
                qa_url(workspace, project, "services/"),
                {"name": "Reset Pin", "module_id": str(module.id)},
                format="json",
            )
            assert r.status_code == 201
        assert [
            s["name"] for s in session_client.get(qa_url(workspace, project, f"services/?module={bps.id}")).data
        ] == [
            "Onboarding",
            "Reset Pin",
        ]

    @pytest.mark.django_db
    def test_a_module_of_another_project_is_refused(self, session_client, workspace, project, create_user):
        foreign = make_module(make_project(workspace, create_user, "OTM"), "BPS")
        r = session_client.post(
            qa_url(workspace, project, "services/"), {"name": "X", "module_id": str(foreign.id)}, format="json"
        )
        assert r.status_code == 404
        imported = session_client.post(
            qa_url(workspace, project, "import/"),
            {"file": upload(), "options": json.dumps({"module_id": str(foreign.id)})},
            format="multipart",
        )
        assert imported.status_code == 400
        assert not QaService.objects.filter(project=project).exists()

    @pytest.mark.django_db
    def test_a_run_takes_only_services_of_its_module(self, session_client, workspace, project):
        bps, cps = make_module(project, "BPS"), make_module(project, "CPS")
        cps_service = make_service(project, module=cps)
        make_case(cps_service, 1)
        response = session_client.post(
            qa_url(workspace, project, "runs/"),
            {"name": "R1", "module_id": str(bps.id), "services": [{"service_id": str(cps_service.id)}]},
            format="json",
        )
        assert response.status_code == 400
        ok = session_client.post(
            qa_url(workspace, project, "runs/"),
            {"name": "R1", "module_id": str(cps.id), "services": [{"service_id": str(cps_service.id)}]},
            format="json",
        )
        assert ok.status_code == 201 and ok.data["module_id"] == str(cps.id)
        assert session_client.get(qa_url(workspace, project, f"runs/?module={bps.id}")).data == []

    @pytest.mark.django_db
    def test_import_needs_a_module_and_export_has_the_report(self, session_client, workspace, project):
        make_module(project, "BPS")
        cps = make_module(project, "CPS")
        no_module = session_client.post(
            qa_url(workspace, project, "import/"),
            {"file": upload(), "options": json.dumps({"module_name": "CPS"})},
            format="multipart",
        )
        assert no_module.status_code == 400
        response = session_client.post(
            qa_url(workspace, project, "import/"),
            {"file": upload(), "options": json.dumps({"module_id": str(cps.id), "run_name": "Regression 1"})},
            format="multipart",
        )
        assert response.status_code == 201, response.data
        assert response.data["module_id"] == str(cps.id)
        run = QaTestRun.objects.get(module=cps)
        export = session_client.get(qa_url(workspace, project, f"export/?run={run.id}"))
        assert export.status_code == 200
        from openpyxl import load_workbook

        book = load_workbook(io.BytesIO(export.content))
        assert {"Instructions", "Test Report", "Overall_Tracker", "Unlink Device"} <= set(book.sheetnames)
        assert book["Overall_Tracker"]["B2"].value == "Unlink Device"
        # with two modules, an export without a run must name its module
        assert session_client.get(qa_url(workspace, project, "export/")).status_code == 404
        assert session_client.get(qa_url(workspace, project, f"export/?module={cps.id}")).status_code == 200

    @pytest.mark.django_db
    def test_service_remark(self, session_client, workspace, project):
        service = make_service(project)
        r = session_client.patch(
            qa_url(workspace, project, f"services/{service.id}/"), {"remark": "Waiting on core"}, format="json"
        )
        assert r.status_code == 200 and r.data["remark"] == "Waiting on core"


@pytest.fixture
def no_activity():
    """QA bugs are not work items, so nothing goes to the work item activity: kept for the tests that name it."""
    yield None


def failed_case(project, title="Login fails"):
    service = make_service(project)
    case = make_case(service, 1, title=title, category="critical", steps="1. Open\n2. Log in", expected_result="Home")
    run = QaTestRun.objects.create(
        project=project, module=service.module, tracker=service.tracker, name="Regression 6", status="active"
    )
    result = QaTestResult.objects.create(project=project, run=run, case=case, result=QaResult.FAILED, remark="500")
    return service, case, run, result


@pytest.mark.contract
class TestBugs:
    @pytest.mark.django_db
    def test_bug_from_a_failed_case_stays_in_qa(self, session_client, workspace, project, no_activity):
        from plane.db.models import Issue, QaBug

        service, case, run, result = failed_case(project)
        QaEvidence.objects.create(project=project, test_result=result, kind="jam", url="https://jam.dev/c/abc")
        response = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {
                "run_id": str(run.id),
                "case_id": str(case.id),
                "name": "Login returns <b>500</b>",
                "steps": "1. Open\n2. Log in <script>",
                "expected_result": "Home page",
                "actual_result": "Server error",
                "severity": "critical",
                "priority": "high",
                "evidence_urls": ["https://jam.dev/c/new-one"],
            },
            format="json",
        )
        assert response.status_code == 201, response.data
        bug = QaBug.objects.get(pk=response.data["id"])
        # not a work item: QA keeps it, numbered in the project
        assert bug.issue_id is None and not Issue.objects.filter(project=project).exists()
        assert response.data["key"] == "BUG-1" and response.data["title"] == "Login returns <b>500</b>"
        assert response.data["priority"] == "high" and response.data["issue"] is None
        assert response.data["source"] == "test_case" and response.data["case"]["key"] == "TC-1"
        # the case's evidence is carried, and the new link added
        assert sorted(e["url"] for e in response.data["evidence"]) == [
            "https://jam.dev/c/abc",
            "https://jam.dev/c/new-one",
        ]
        detail = session_client.get(qa_url(workspace, project, f"runs/{run.id}/results/{case.id}/"))
        assert detail.data["bug_id"] == str(bug.id) and detail.data["bug"]["key"] == "BUG-1"
        again = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": str(run.id), "case_id": str(case.id), "name": "Again", "priority": "high"},
            format="json",
        )
        assert again.status_code == 400

    @pytest.mark.django_db
    def test_a_defect_found_outside_the_test_cases(self, session_client, workspace, project, no_activity):
        service = make_service(project)
        response = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {
                "module_id": str(service.module_id),
                "service_id": str(service.id),
                "name": "Typo on the dashboard",
                "severity": "ui",
                "priority": "low",
            },
            format="json",
        )
        assert response.status_code == 201, response.data
        assert response.data["source"] == "exploratory" and response.data["case"] is None
        assert response.data["service_name"] == "Onboarding"
        listing = session_client.get(qa_url(workspace, project, f"bugs/?module={service.module_id}&source=exploratory"))
        assert [b["title"] for b in listing.data] == ["Typo on the dashboard"]
        one = session_client.get(qa_url(workspace, project, f"bugs/{response.data['id']}/"))
        assert one.status_code == 200 and one.data["key"] == "BUG-1"

    @pytest.mark.django_db
    def test_required_fields_and_evidence_rules(self, session_client, workspace, project, no_activity):
        service, case, run, result = failed_case(project)
        session_client.patch(
            ws_url(workspace, "settings/"),
            {"required_bug_fields": ["steps", "found_in_build", "environment"], "evidence_required": "critical_major"},
            format="json",
        )
        response = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": str(run.id), "case_id": str(case.id), "name": "X", "severity": "critical"},
            format="json",
        )
        assert response.status_code == 400
        assert set(response.data) == {"steps", "found_in_build", "environment", "priority", "evidence"}
        ok = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {
                "run_id": str(run.id),
                "case_id": str(case.id),
                "name": "X",
                "severity": "critical",
                "priority": "medium",
                "steps": "1. Open",
                "found_in_build": "2.4.0",
                "environment": "UAT",
                "evidence_urls": ["https://jam.dev/c/xyz"],
            },
            format="json",
        )
        assert ok.status_code == 201, ok.data
        bad_link = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"name": "Y", "priority": "low", "evidence_urls": ["http://evil.example/c/1"]},
            format="json",
        )
        assert bad_link.status_code == 400

    @pytest.mark.django_db
    def test_bugs_stay_inside_the_project(self, session_client, workspace, project, members, create_user, no_activity):
        other = make_project(workspace, create_user, "OTB")
        _, foreign_case, foreign_run, _ = failed_case(other)
        response = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": str(foreign_run.id), "case_id": str(foreign_case.id), "name": "X", "priority": "low"},
            format="json",
        )
        assert response.status_code == 404
        stranger = make_user("stranger")
        made = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"name": "Z", "priority": "low", "assignee_ids": [str(stranger.id), str(members["qa"].id)]},
            format="json",
        )
        # an assignee from outside the project is refused
        assert made.status_code == 400 and "assignee" in made.data
        made = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"name": "Z", "priority": "low", "assignee_ids": [str(members["qa"].id)]},
            format="json",
        )
        assert made.status_code == 201 and made.data["assignee_ids"] == [str(members["qa"].id)]
        assert client_for(members["guest"]).get(qa_url(workspace, project, "bugs/")).status_code == 403
        off = make_project(workspace, create_user, "NOB", qa=False)
        assert (
            session_client.post(
                qa_url(workspace, off, "bugs/"), {"name": "Q", "priority": "low"}, format="json"
            ).status_code
            == 403
        )


@pytest.mark.contract
class TestResultValues:
    @pytest.mark.django_db
    def test_defaults_add_edit_and_admin_only(self, session_client, workspace, project, members):
        url = ws_url(workspace, "result-values/")
        values = session_client.get(url).data
        assert [v["key"] for v in values][:3] == ["passed", "passed_remark", "failed"]
        assert next(v for v in values if v["key"] == "failed")["protected"] is True
        assert client_for(members["qa"]).get(url).status_code == 200
        assert (
            client_for(members["qa"]).post(url, {"label": "X", "counts_as": "failed"}, format="json").status_code == 403
        )

        created = session_client.post(
            url, {"label": "Retest later", "counts_as": "blocked", "tone": "purple", "shortcut": "L"}, format="json"
        )
        assert created.status_code == 201, created.data
        value = next(v for v in created.data if v["label"] == "Retest later")
        assert value["key"] == "retest_later" and value["shortcut"] == "l"
        # names and shortcuts are unique
        assert (
            session_client.post(url, {"label": "retest later", "counts_as": "failed"}, format="json").status_code == 400
        )
        assert (
            session_client.post(
                url, {"label": "Other", "counts_as": "failed", "shortcut": "p"}, format="json"
            ).status_code
            == 400
        )

        failed = next(v for v in values if v["key"] == "failed")
        detail = ws_url(workspace, f"result-values/{failed['id']}/")
        renamed = session_client.patch(detail, {"label": "Fail"}, format="json")
        assert renamed.status_code == 200 and any(v["label"] == "Fail" for v in renamed.data)
        assert session_client.patch(detail, {"counts_as": "passed"}, format="json").status_code == 400
        assert session_client.delete(detail).status_code == 400

        ordered = [v["id"] for v in reversed(renamed.data)]
        reorder = session_client.post(ws_url(workspace, "result-values/order/"), {"ids": ordered}, format="json")
        assert reorder.status_code == 200 and [v["id"] for v in reorder.data] == ordered

    @pytest.mark.django_db
    def test_a_new_value_counts_and_deleting_moves_its_results(self, session_client, workspace, project):
        url = ws_url(workspace, "result-values/")
        session_client.get(url)
        created = session_client.post(url, {"label": "Env down", "counts_as": "blocked"}, format="json").data
        env = next(v for v in created if v["key"] == "env_down")
        service = make_service(project)
        case = make_case(service, 1)
        run = session_client.post(
            qa_url(workspace, project, "runs/"),
            {"name": "R1", "module_id": str(service.module_id), "services": [{"service_id": str(service.id)}]},
            format="json",
        ).data
        result_url = qa_url(workspace, project, f"runs/{run['id']}/results/{case.id}/")
        assert session_client.patch(result_url, {"result": "env_down"}, format="json").status_code == 200
        assert session_client.patch(result_url, {"result": "nonsense"}, format="json").status_code == 400
        totals = session_client.get(qa_url(workspace, project, f"runs/{run['id']}/summary/")).data["totals"]
        assert totals["blocked"] == 1 and totals["blocked_reasons"] == {"env_down": 1}

        detail = ws_url(workspace, f"result-values/{env['id']}/")
        refused = session_client.delete(detail)
        assert refused.status_code == 400 and refused.data["in_use"] == 1
        assert session_client.delete(f"{detail}?replace_with=env_down").status_code == 400
        assert session_client.delete(f"{detail}?replace_with=blocked_c").status_code == 200
        assert QaTestResult.objects.get(run_id=run["id"], case=case).result == "blocked_c"


@pytest.mark.contract
class TestDefectStatuses:
    @pytest.mark.django_db
    def test_defaults_crud_and_default(self, session_client, workspace, project, members):
        url = ws_url(workspace, "defect-statuses/")
        statuses = session_client.get(url).data
        assert [s["name"] for s in statuses] == ["Open", "In Progress", "Ready for Test", "Failed", "Passed", "Blocked"]
        assert statuses[0]["is_default"] is True
        assert client_for(members["qa"]).post(url, {"name": "Fixed"}, format="json").status_code == 403

        created = session_client.post(url, {"name": "Fixed", "kind": "in_progress", "color": "#00aa00"}, format="json")
        assert created.status_code == 201 and created.data[-1]["color"] == "#00AA00"
        assert session_client.post(url, {"name": "fixed"}, format="json").status_code == 400
        assert session_client.post(url, {"name": "Bad", "color": "red"}, format="json").status_code == 400

        fixed = created.data[-1]
        made_default = session_client.patch(
            ws_url(workspace, f"defect-statuses/{fixed['id']}/"), {"is_default": True}, format="json"
        ).data
        assert [s["name"] for s in made_default if s["is_default"]] == ["Fixed"]
        # deleting the default hands it on
        assert session_client.delete(ws_url(workspace, f"defect-statuses/{fixed['id']}/")).status_code == 200
        left = session_client.get(url).data
        assert len([s for s in left if s["is_default"]]) == 1

    @pytest.mark.django_db
    def test_a_bug_moves_through_statuses_and_a_retest_updates_its_case(
        self, session_client, workspace, project, members, no_activity
    ):
        from plane.db.models import QaBug, State

        State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
        service, case, run, result = failed_case(project)
        created = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": str(run.id), "case_id": str(case.id), "name": "Login fails", "priority": "high",
             "steps": "1. Open", "expected_result": "Home", "actual_result": "500"},
            format="json",
        )  # fmt: skip
        assert created.status_code == 201, created.data
        assert created.data["status"]["name"] == "Open"
        statuses = {s["name"]: s for s in session_client.get(ws_url(workspace, "defect-statuses/")).data}
        bug_url = qa_url(workspace, project, f"bugs/{created.data['id']}/")

        # any member moves it on; the failed case shows the status
        moved = client_for(members["qa"]).patch(
            bug_url, {"status_id": statuses["Ready for Test"]["id"], "note": "Fixed in build 42"}, format="json"
        )
        assert moved.status_code == 200 and moved.data["status"]["name"] == "Ready for Test"
        assert moved.data["case_updated"] is False
        listed = session_client.get(qa_url(workspace, project, f"runs/{run.id}/results/?result=failed")).data
        assert listed[0]["bug"]["status"]["name"] == "Ready for Test"

        passed = session_client.patch(bug_url, {"status_id": statuses["Passed"]["id"]}, format="json")
        assert passed.status_code == 200 and passed.data["case_updated"] is True
        result.refresh_from_db()
        assert result.result == "passed"
        history = passed.data["history"]
        assert [(h["from_name"], h["to_name"]) for h in history] == [
            ("Open", "Ready for Test"),
            ("Ready for Test", "Passed"),
        ]
        assert history[0]["note"] == "Fixed in build 42"

        # a status in use cannot go without a replacement
        passed_url = ws_url(workspace, f"defect-statuses/{statuses['Passed']['id']}/")
        assert session_client.delete(passed_url).status_code == 400
        assert session_client.delete(f"{passed_url}?replace_with={statuses['Open']['id']}").status_code == 200
        assert str(QaBug.objects.get(pk=created.data["id"]).status_id) == statuses["Open"]["id"]

        # a closed run keeps its result
        run.status = "closed"
        run.save()
        session_client.patch(bug_url, {"status_id": statuses["Failed"]["id"]}, format="json")
        result.refresh_from_db()
        assert result.result == "passed"
        other = session_client.patch(bug_url, {"status_id": str(uuid4())}, format="json")
        assert other.status_code == 400


@pytest.mark.contract
class TestRunEdit:
    @pytest.mark.django_db
    def test_edit_a_run_and_its_qas(self, session_client, workspace, project, members, create_user):
        service = make_service(project)
        other = make_service(project, name="Payments", module=service.module)
        make_case(service, 1)
        make_case(other, 1)
        run = session_client.post(
            qa_url(workspace, project, "runs/"),
            {
                "name": "R1",
                "module_id": str(service.module_id),
                "services": [{"service_id": str(service.id)}, {"service_id": str(other.id)}],
            },
            format="json",
        ).data
        url = qa_url(workspace, project, f"runs/{run['id']}/")
        qa = members["qa"]
        edited = session_client.patch(
            url,
            {
                "name": "Regression 7",
                "build": "2.5.0",
                "environment": "QA",
                "services": [{"service_id": str(service.id), "assigned_qa_id": str(qa.id)}],
            },
            format="json",
        )
        assert edited.status_code == 200, edited.data
        assert (edited.data["name"], edited.data["build"], edited.data["environment"]) == (
            "Regression 7",
            "2.5.0",
            "QA",
        )
        rows = QaTestResult.objects.filter(run_id=run["id"])
        assert rows.get(case__service=service).assigned_qa_id == qa.id
        assert rows.get(case__service=other).assigned_qa_id is None
        # a QA outside the project, a bad payload or a blank name change nothing
        outsider = make_user("outsider")
        bad = session_client.patch(
            url, {"name": "X", "services": [{"service_id": str(other.id), "assigned_qa_id": str(outsider.id)}]},
            format="json",
        )  # fmt: skip
        assert bad.status_code == 400
        assert session_client.patch(url, {"services": [{"service_id": "nope"}]}, format="json").status_code == 400
        assert session_client.patch(url, {"name": "   "}, format="json").status_code == 400
        assert QaTestRun.objects.get(pk=run["id"]).name == "Regression 7"


@pytest.mark.contract
class TestOptions:
    @pytest.mark.django_db
    def test_severity_priority_and_label_lists(self, session_client, workspace, project, members):
        url = ws_url(workspace, "options/")
        assert session_client.get(url).status_code == 400
        severities = session_client.get(f"{url}?kind=severity").data
        assert [s["key"] for s in severities] == ["critical", "major", "minor", "ui"]
        assert [s["needs_evidence"] for s in severities] == [True, True, False, False]
        assert client_for(members["qa"]).get(f"{url}?kind=label").status_code == 200
        assert client_for(members["qa"]).post(url, {"kind": "label", "name": "X"}, format="json").status_code == 403

        added = session_client.post(
            url, {"kind": "priority", "name": "Blocker", "color": "#aa0000", "issue_priority": "urgent"}, format="json"
        )
        assert added.status_code == 201 and added.data[-1]["key"] == "blocker"
        assert added.data[-1]["color"] == "#AA0000"
        assert session_client.post(url, {"kind": "priority", "name": "blocker"}, format="json").status_code == 400
        assert (
            session_client.post(url, {"kind": "label", "name": "Y", "color": "red"}, format="json").status_code == 400
        )

        # a severity in use is replaced when deleted
        service = make_service(project)
        case = make_case(service, 1, category="minor")
        minor = next(s for s in severities if s["key"] == "minor")
        detail = ws_url(workspace, f"options/{minor['id']}/")
        assert session_client.delete(detail).status_code == 400
        assert session_client.delete(f"{detail}?replace_with=major").status_code == 200
        case.refresh_from_db()
        assert case.category == "major"
        # cases only take the workspace's severities
        bad = session_client.patch(
            qa_url(workspace, project, f"cases/{case.id}/"), {"category": "minor"}, format="json"
        )
        assert bad.status_code == 400

    @pytest.mark.django_db
    def test_a_bug_takes_the_workspace_priority_and_labels(self, session_client, workspace, project, no_activity):
        from plane.db.models import QaBug

        session_client.post(
            ws_url(workspace, "options/"),
            {"kind": "priority", "name": "Blocker", "color": "#AA0000", "issue_priority": "urgent"},
            format="json",
        )
        labels = session_client.get(ws_url(workspace, "options/?kind=label")).data
        security = next(label for label in labels if label["name"] == "Security")
        service = make_service(project)
        created = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"module_id": str(service.module_id), "name": "Token leak", "priority": "blocker",
             "severity": "critical", "labels": [security["key"]]},
            format="json",
        )  # fmt: skip
        assert created.status_code == 201, created.data
        bug = QaBug.objects.get(pk=created.data["id"])
        assert bug.priority == "blocker" and bug.labels == ["security"] and bug.severity == "critical"
        unknown = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"module_id": str(service.module_id), "name": "X", "priority": "nope"},
            format="json",
        )
        assert unknown.status_code == 400 and "priority" in unknown.data


@pytest.mark.contract
class TestSeveralQas:
    @pytest.mark.django_db
    def test_several_qas_split_a_service_in_order(self, session_client, workspace, project, members):
        service = make_service(project)
        for n in range(1, 5):
            make_case(service, n)
        qa, qa2 = members["qa"], members["qa2"]
        run = session_client.post(
            qa_url(workspace, project, "runs/"),
            {"name": "R1", "module_id": str(service.module_id),
             "services": [{"service_id": str(service.id), "assigned_qa_ids": [str(qa.id), str(qa2.id)]}]},
            format="json",
        )  # fmt: skip
        assert run.status_code == 201, run.data
        order = lambda: list(  # noqa: E731
            QaTestResult.objects.filter(run_id=run.data["id"])
            .order_by("case__number")
            .values_list("assigned_qa_id", flat=True)
        )
        assert order() == [qa.id, qa.id, qa2.id, qa2.id]
        assert sorted(run.data["qa_ids"]) == sorted([str(qa.id), str(qa2.id)])
        edited = session_client.patch(
            qa_url(workspace, project, f"runs/{run.data['id']}/"),
            {"services": [{"service_id": str(service.id), "assigned_qa_ids": [str(qa2.id)]}]},
            format="json",
        )
        assert edited.status_code == 200 and order() == [qa2.id] * 4
        bad = session_client.post(
            qa_url(workspace, project, "runs/"),
            {"name": "R2", "module_id": str(service.module_id),
             "services": [{"service_id": str(service.id), "assigned_qa_ids": ["not-a-uuid"]}]},
            format="json",
        )  # fmt: skip
        assert bad.status_code == 400


@pytest.mark.contract
class TestRunCaseSelection:
    @pytest.mark.django_db
    def test_a_run_takes_chosen_cases_and_edits_them(self, session_client, workspace, project, no_activity):
        from plane.db.models import State

        State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
        service = make_service(project)
        other = make_service(project, name="Payments", module=service.module)
        cases = [make_case(service, n) for n in range(1, 5)]
        other_case = make_case(other, 1)
        created = session_client.post(
            qa_url(workspace, project, "runs/"),
            {"name": "R1", "module_id": str(service.module_id),
             "services": [{"service_id": str(service.id), "case_ids": [str(cases[0].id), str(cases[2].id)]}]},
            format="json",
        )  # fmt: skip
        assert created.status_code == 201, created.data
        in_run = lambda: set(  # noqa: E731
            QaTestResult.objects.filter(run_id=created.data["id"]).values_list("case_id", flat=True)
        )
        assert in_run() == {cases[0].id, cases[2].id}

        url = qa_url(workspace, project, f"runs/{created.data['id']}/")
        edited = session_client.patch(
            url,
            {"services": [
                {"service_id": str(service.id), "case_ids": [str(cases[2].id), str(cases[3].id)]},
                {"service_id": str(other.id), "case_ids": [str(other_case.id)]},
            ]},
            format="json",
        )  # fmt: skip
        assert edited.status_code == 200, edited.data
        assert in_run() == {cases[2].id, cases[3].id, other_case.id}
        assert edited.data["counts"]["total"] == 3

        # a case with a bug stays in the run
        QaTestResult.objects.filter(run_id=created.data["id"], case=cases[2]).update(result="failed")
        bug = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": created.data["id"], "case_id": str(cases[2].id), "name": "Broken", "priority": "high"},
            format="json",
        )
        assert bug.status_code == 201, bug.data
        refused = session_client.patch(
            url, {"services": [{"service_id": str(service.id), "case_ids": [str(cases[3].id)]}]}, format="json"
        )
        assert refused.status_code == 400
        assert (
            session_client.patch(
                url, {"services": [{"service_id": str(service.id), "case_ids": "x"}]}, format="json"
            ).status_code
            == 400
        )
        # emptying a service takes it out of the run
        emptied = session_client.patch(
            url, {"services": [{"service_id": str(other.id), "case_ids": []}]}, format="json"
        )
        assert emptied.status_code == 200 and other_case.id not in in_run()


@pytest.mark.contract
class TestBugEdit:
    @pytest.mark.django_db
    def test_edit_and_delete_a_bug(self, session_client, workspace, project, members):
        service, case, run, result = failed_case(project)
        made = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": str(run.id), "case_id": str(case.id), "name": "Login fails", "priority": "high"},
            format="json",
        ).data
        url = qa_url(workspace, project, f"bugs/{made['id']}/")
        qa = members["qa"]
        edited = client_for(qa).patch(
            url,
            {"name": "Login fails on Android", "steps": "1. Open", "severity": "major", "priority": "urgent",
             "labels": ["ui"], "assignee_ids": [str(qa.id)], "environment": "QA"},
            format="json",
        )  # fmt: skip
        assert edited.status_code == 200, edited.data
        assert edited.data["title"] == "Login fails on Android" and edited.data["steps"] == "1. Open"
        assert (edited.data["severity"], edited.data["priority"], edited.data["labels"]) == ("major", "urgent", ["ui"])
        assert edited.data["assignee_ids"] == [str(qa.id)]
        assert session_client.patch(url, {"priority": "nope"}, format="json").status_code == 400
        assert session_client.patch(url, {"name": "  "}, format="json").status_code == 400
        # only an admin or the reporter deletes; the case is then free for a new bug
        assert client_for(qa).delete(url).status_code == 403
        assert session_client.delete(url).status_code == 204
        assert session_client.get(url).status_code == 404
        again = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": str(run.id), "case_id": str(case.id), "name": "Login fails", "priority": "high"},
            format="json",
        )
        assert again.status_code == 201 and again.data["key"] == "BUG-2"


@pytest.mark.contract
class TestTrackers:
    @pytest.mark.django_db
    def test_workspace_trackers_and_their_own_lists(self, session_client, workspace, project, members):
        trackers = session_client.get(ws_url(workspace, "trackers/")).data
        assert [t["key"] for t in trackers] == ["qa", "security", "call_center"]
        assert [t["has_test_cases"] for t in trackers] == [True, False, False]
        assert (
            client_for(members["qa"]).post(ws_url(workspace, "trackers/"), {"name": "X"}, format="json").status_code
            == 403
        )
        added = session_client.post(
            ws_url(workspace, "trackers/"),
            {"name": "Customer feedback", "prefix": "cf", "color": "#00aa00"},
            format="json",
        )
        assert added.status_code == 201 and added.data[-1]["key"] == "customer_feedback"
        assert added.data[-1]["prefix"] == "CF"
        # each tracker has its own labels
        security = trackers[1]
        session_client.post(
            ws_url(workspace, "options/"),
            {"kind": "label", "name": "Pentest", "tracker_id": security["id"]},
            format="json",
        )
        qa_labels = [o["name"] for o in session_client.get(ws_url(workspace, "options/?kind=label&tracker=qa")).data]
        sec_labels = [
            o["name"]
            for o in session_client.get(ws_url(workspace, f"options/?kind=label&tracker={security['id']}")).data
        ]
        assert "Pentest" in sec_labels and "Pentest" not in qa_labels
        # a tracker with issues stays; an empty one goes
        cf = added.data[-1]
        assert session_client.delete(ws_url(workspace, f"trackers/{cf['id']}/")).status_code == 200

    @pytest.mark.django_db
    def test_projects_choose_trackers_and_issues_stay_in_theirs(self, session_client, workspace, project, members):
        url = qa_url(workspace, project, "trackers/")
        listed = session_client.get(url).data
        assert [t["enabled"] for t in listed] == [True, False, False]
        security = listed[1]
        # not used by the project yet
        assert session_client.get(qa_url(workspace, project, f"bugs/?tracker={security['id']}")).status_code == 404
        assert client_for(members["qa"]).put(url, {"tracker_ids": [security["id"]]}, format="json").status_code == 403
        assert session_client.put(url, {"tracker_ids": []}, format="json").status_code == 400
        chosen = session_client.put(url, {"tracker_ids": [listed[0]["id"], security["id"]]}, format="json")
        assert [t["enabled"] for t in chosen.data] == [True, True, False]

        made = session_client.post(
            qa_url(workspace, project, f"bugs/?tracker={security['id']}"),
            {"name": "Token in logs", "priority": "high"},
            format="json",
        )
        assert made.status_code == 201, made.data
        assert made.data["key"] == "SEC-1" and made.data["tracker_id"] == security["id"]
        assert session_client.get(qa_url(workspace, project, "bugs/?tracker=qa")).data == []
        assert len(session_client.get(qa_url(workspace, project, "bugs/?tracker=security")).data) == 1
        # Security has no test cases
        module = make_module(project)
        refused = session_client.post(
            qa_url(workspace, project, f"services/?tracker={security['id']}"),
            {"name": "Login", "module_id": str(module.id)},
            format="json",
        )
        assert refused.status_code == 404


class TestTrackerTeamspaces:
    """A tracker tied to teamspaces is on in exactly the projects where one of them is enabled."""

    @pytest.mark.django_db
    def test_tracker_follows_its_teamspace(self, session_client, workspace, project, members):
        security_team = GlobalTeam.objects.create(workspace=workspace, name="Security team")
        other_team = GlobalTeam.objects.create(workspace=workspace, name="Frontend")
        trackers = session_client.get(ws_url(workspace, "trackers/")).data
        security = trackers[1]
        assert security["team_ids"] == []

        # only the workspace's teamspaces, and only admins
        url = ws_url(workspace, f"trackers/{security['id']}/")
        assert session_client.patch(url, {"team_ids": [str(uuid4())]}, format="json").status_code == 400
        assert session_client.patch(url, {"team_ids": ["nope"]}, format="json").status_code == 400
        assert (
            client_for(members["qa"]).patch(url, {"team_ids": [str(security_team.id)]}, format="json").status_code
            == 403
        )
        saved = session_client.patch(url, {"team_ids": [str(security_team.id)]}, format="json")
        assert saved.status_code == 200
        assert next(t for t in saved.data if t["id"] == security["id"])["team_ids"] == [str(security_team.id)]

        project_url = qa_url(workspace, project, "trackers/")
        listed = {t["key"]: t for t in session_client.get(project_url).data}
        assert listed["security"]["by_teamspace"] and not listed["security"]["enabled"]

        # another teamspace does not turn it on; its own does
        ProjectTeam.objects.create(project=project, workspace=workspace, global_team=other_team, name="Frontend")
        assert not {t["key"]: t for t in session_client.get(project_url).data}["security"]["enabled"]
        team = ProjectTeam.objects.create(
            project=project, workspace=workspace, global_team=security_team, name="Security team"
        )
        assert {t["key"]: t for t in session_client.get(project_url).data}["security"]["enabled"]
        assert session_client.get(qa_url(workspace, project, "bugs/?tracker=security")).status_code == 200

        # turning it off by hand does nothing: it follows the teamspace
        qa = listed["qa"]
        kept = session_client.put(project_url, {"tracker_ids": [qa["id"]]}, format="json")
        assert {t["key"]: t for t in kept.data}["security"]["enabled"]

        # disabling the teamspace turns it off
        team.delete()
        assert not {t["key"]: t for t in session_client.get(project_url).data}["security"]["enabled"]

    @pytest.mark.django_db
    def test_project_keeps_a_tracker_when_one_comes_from_a_teamspace(self, session_client, workspace, project):
        qa_team = GlobalTeam.objects.create(workspace=workspace, name="QA team")
        tracker = qa_tracker(project)
        tracker.teams.add(qa_team)
        ProjectTeam.objects.create(project=project, workspace=workspace, global_team=qa_team, name="QA team")
        # no hand-picked trackers: the teamspace one is enough
        ok = session_client.put(qa_url(workspace, project, "trackers/"), {"tracker_ids": []}, format="json")
        assert ok.status_code == 200
        assert [t["key"] for t in ok.data if t["enabled"]] == ["qa"]
        # without the teamspace the project would be left with none
        ProjectTeam.objects.filter(project=project).delete()
        security = next(t for t in ensure_trackers(project.workspace_id) if t.key == "security")
        QaProjectSettings.objects.get(project=project).trackers.set([security])
        refused = session_client.put(qa_url(workspace, project, "trackers/"), {"tracker_ids": []}, format="json")
        assert refused.status_code == 400


class TestIssuesReport:
    """Every tracker has a report of its issues across the project."""

    @pytest.mark.django_db
    def test_report_counts_a_trackers_issues(self, session_client, workspace, project, members, no_activity):
        url = qa_url(workspace, project, "trackers/")
        listed = session_client.get(url).data
        security = listed[1]
        session_client.put(url, {"tracker_ids": [listed[0]["id"], security["id"]]}, format="json")
        bugs = qa_url(workspace, project, f"bugs/?tracker={security['id']}")
        made = [
            session_client.post(bugs, {"name": name, "priority": "high", "assignee_ids": assignees}, format="json").data
            for name, assignees in [("Token in logs", [str(members["qa"].id)]), ("Open redirect", []), ("XSS", [])]
        ]
        statuses = {
            s["name"]: s
            for s in session_client.get(ws_url(workspace, f"defect-statuses/?tracker={security['id']}")).data
        }
        session_client.patch(
            qa_url(workspace, project, f"bugs/{made[1]['id']}/?tracker={security['id']}"),
            {"status_id": statuses["Passed"]["id"]},
            format="json",
        )

        report = session_client.get(qa_url(workspace, project, f"issues-report/?tracker={security['id']}"))
        assert report.status_code == 200, report.data
        data = report.data
        assert (data["total"], data["open"], data["resolved"]) == (3, 2, 1)
        assert data["opened_last_7_days"] == 3 and data["resolved_last_7_days"] == 1
        assert {s["name"]: s["count"] for s in data["by_status"]}["Passed"] == 1
        assert next(p for p in data["by_priority"] if p["key"] == "high")["count"] == 3
        assert data["by_assignee"] == [{"user_id": str(members["qa"].id), "count": 1, "open": 1}]
        assert data["unassigned"] == {"count": 2, "open": 1} and data["unassigned_open"] == 1
        assert len(data["weeks"]) == 8 and data["weeks"][-1]["opened"] == 3 and data["weeks"][-1]["resolved"] == 1
        # the QA tracker's report holds none of them
        assert session_client.get(qa_url(workspace, project, "issues-report/?tracker=qa")).data["total"] == 0
        # a member reads it; someone outside the project does not
        assert client_for(members["qa"]).get(qa_url(workspace, project, "issues-report/")).status_code == 200
        assert client_for(make_user("outsider")).get(qa_url(workspace, project, "issues-report/")).status_code == 403


class TestTrackerPermissions:
    """Per tab, the teamspaces that may view and edit it; empty is every project member; admins always may."""

    @pytest.mark.django_db
    def test_tab_permissions(self, session_client, workspace, project, members, no_activity):
        from plane.db.models import GlobalTeamMember

        testers = GlobalTeam.objects.create(workspace=workspace, name="Testers")
        managers = GlobalTeam.objects.create(workspace=workspace, name="Managers")
        GlobalTeamMember.objects.create(workspace=workspace, team=testers, member=members["qa"])
        GlobalTeamMember.objects.create(workspace=workspace, team=managers, member=members["qa2"])
        qa = qa_tracker(project)
        url = ws_url(workspace, f"trackers/{qa.id}/")

        # only known tabs and the workspace's teamspaces
        bad_tab = session_client.patch(url, {"permissions": {"nope": {"view": []}}}, format="json")
        assert bad_tab.status_code == 400
        foreign = session_client.patch(url, {"permissions": {"issues": {"view": [str(uuid4())]}}}, format="json")
        assert foreign.status_code == 400
        rules = {
            "issues": {"view": [str(testers.id)], "edit": [str(testers.id)]},
            "report": {"view": [str(managers.id)], "edit": []},
            "cases": {"view": [], "edit": [str(testers.id)]},
        }
        saved = session_client.patch(url, {"permissions": rules}, format="json")
        assert saved.status_code == 200
        assert next(t for t in saved.data if t["id"] == str(qa.id))["permissions"]["report"]["view"] == [
            str(managers.id)
        ]

        bugs = qa_url(workspace, project, "bugs/")
        tester, manager = client_for(members["qa"]), client_for(members["qa2"])
        # issues: testers see and raise them; managers do not
        assert tester.get(bugs).status_code == 200
        assert tester.post(bugs, {"name": "Crash", "priority": "high"}, format="json").status_code == 201
        assert manager.get(bugs).status_code == 403
        assert manager.post(bugs, {"name": "Crash 2", "priority": "high"}, format="json").status_code == 403
        # report: only managers (and admins)
        report = qa_url(workspace, project, "issues-report/")
        assert manager.get(report).status_code == 200
        assert tester.get(report).status_code == 403
        assert session_client.get(report).status_code == 200
        # cases: everyone sees them, only testers change them
        module = make_module(project)
        services = qa_url(workspace, project, "services/")
        assert manager.get(f"{services}?module={module.id}").status_code == 200
        body = {"name": "Login", "module_id": str(module.id)}
        assert manager.post(services, body, format="json").status_code == 403
        assert tester.post(services, body, format="json").status_code == 201

        # each person learns what they may do
        listed = {t["key"]: t for t in manager.get(qa_url(workspace, project, "trackers/")).data}
        access = listed["qa"]["access"]
        assert access["issues"] == {"view": False, "edit": False}
        assert access["report"] == {"view": True, "edit": True}
        assert access["cases"] == {"view": True, "edit": False}
        assert access["runs"] == {"view": True, "edit": True}
        admin_access = {t["key"]: t for t in session_client.get(qa_url(workspace, project, "trackers/")).data}
        assert all(v == {"view": True, "edit": True} for v in admin_access["qa"]["access"].values())


class TestTrackersReport:
    """Every tracker of the project at a glance, for those whose report the person may see."""

    @pytest.mark.django_db
    def test_trackers_report(self, session_client, workspace, project, members, no_activity):
        from plane.db.models import GlobalTeamMember

        url = qa_url(workspace, project, "trackers/")
        listed = session_client.get(url).data
        security = listed[1]
        session_client.put(url, {"tracker_ids": [listed[0]["id"], security["id"]]}, format="json")
        session_client.post(
            qa_url(workspace, project, f"bugs/?tracker={security['id']}"),
            {"name": "OTP brute force", "priority": "high"},
            format="json",
        )
        service, case, run, result = failed_case(project)

        report = session_client.get(qa_url(workspace, project, "trackers-report/")).data
        rows = {r["tracker"]["name"]: r for r in report}
        assert set(rows) == {"QA", "Security"}
        assert rows["Security"]["issues"] == {**rows["Security"]["issues"], "total": 1, "open": 1, "resolved": 0}
        assert rows["Security"]["tests"] is None
        tests = rows["QA"]["tests"]
        assert tests["cases"] >= 1 and tests["totals"]["failed"] == 1
        assert [r["name"] for r in tests["runs"]] == [run.name]

        # a tracker whose report the person may not see is left out
        managers = GlobalTeam.objects.create(workspace=workspace, name="Managers")
        GlobalTeamMember.objects.create(workspace=workspace, team=managers, member=members["qa2"])
        session_client.patch(
            ws_url(workspace, f"trackers/{security['id']}/"),
            {"permissions": {"report": {"view": [str(managers.id)], "edit": []}}},
            format="json",
        )
        seen = client_for(members["qa"]).get(qa_url(workspace, project, "trackers-report/")).data
        assert [r["tracker"]["name"] for r in seen] == ["QA"]
        seen2 = client_for(members["qa2"]).get(qa_url(workspace, project, "trackers-report/")).data
        assert [r["tracker"]["name"] for r in seen2] == ["QA", "Security"]


class TestClosedRunIsFrozen:
    @pytest.mark.django_db
    def test_nothing_changes_in_a_closed_run(self, session_client, workspace, project, members, no_activity):
        service, case, run, result = failed_case(project)
        run.status = QaTestRun.Status.CLOSED
        run.save()
        base = qa_url(workspace, project, f"runs/{run.id}/")
        # no result, remark, QA, evidence, case list or issue from its cases
        result_url = base + f"results/{case.id}/"
        assert session_client.patch(result_url, {"result": "passed"}, format="json").status_code == 400
        assert session_client.patch(result_url, {"remark": "x"}, format="json").status_code == 400
        assert (
            session_client.patch(
                base,
                {"services": [{"service_id": str(service.id), "assigned_qa_ids": [str(members["qa"].id)]}]},
                format="json",
            ).status_code
            == 400
        )
        assert session_client.patch(base, {"name": "Renamed"}, format="json").status_code == 400
        made = session_client.post(
            qa_url(workspace, project, "bugs/"),
            {"run_id": str(run.id), "case_id": str(case.id), "name": "Late bug", "priority": "high",
             "steps": "s", "expected_result": "e", "actual_result": "a"},
            format="json",
        )  # fmt: skip
        assert made.status_code == 400
        # its case cannot be deleted either: the closed run's history keeps it
        assert session_client.delete(qa_url(workspace, project, f"cases/{case.id}/")).status_code == 400
        # only an admin reopens it
        assert client_for(members["qa"]).patch(base, {"status": "active"}, format="json").status_code == 403


class TestDefectWorkflow:
    """Per status: who moves an issue to it, who changes an issue at it; teamspaces' own statuses; the issue's team."""

    @pytest.mark.django_db
    def test_workflow(self, session_client, workspace, project, members, no_activity):
        from plane.db.models import GlobalTeamMember

        qa_team = GlobalTeam.objects.create(workspace=workspace, name="QA")
        backend = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        GlobalTeamMember.objects.create(workspace=workspace, team=qa_team, member=members["qa"])
        GlobalTeamMember.objects.create(workspace=workspace, team=backend, member=members["qa2"])
        tracker = qa_tracker(project)
        tracker.teams.add(qa_team)
        ProjectTeam.objects.create(project=project, workspace=workspace, global_team=qa_team, name="QA")
        statuses = {s["name"]: s for s in session_client.get(ws_url(workspace, "defect-statuses/")).data}

        # the matrix: only QA closes or passes, and only QA touches a closed issue; Backend starts the fix
        bad = session_client.patch(
            ws_url(workspace, f"defect-statuses/{statuses['Passed']['id']}/"),
            {"set_team_ids": [str(uuid4())]},
            format="json",
        )
        assert bad.status_code == 400
        for name, body in {
            "Passed": {"set_team_ids": [str(qa_team.id)], "edit_team_ids": [str(qa_team.id)]},
            "In Progress": {"set_team_ids": [str(backend.id)]},
        }.items():
            saved = session_client.patch(
                ws_url(workspace, f"defect-statuses/{statuses[name]['id']}/"), body, format="json"
            )
            assert saved.status_code == 200, saved.data
        # a teamspace's own status
        made = session_client.post(
            ws_url(workspace, "defect-statuses/"),
            {"name": "Deployed to QA", "kind": "ready_for_test", "color": "#7B61FF", "set_team_ids": [str(backend.id)]},
            format="json",
        )
        assert made.status_code == 201, made.data
        deployed = next(s for s in made.data if s["name"] == "Deployed to QA")
        assert deployed["set_team_ids"] == [str(backend.id)]

        tester, developer = client_for(members["qa"]), client_for(members["qa2"])
        bug = tester.post(qa_url(workspace, project, "bugs/"), {"name": "Crash", "priority": "high"}, format="json")
        assert bug.status_code == 201, bug.data
        # a new issue starts with its reporter's teamspace tied to the tracker
        assert bug.data["team_id"] == str(qa_team.id)
        url = qa_url(workspace, project, f"bugs/{bug.data['id']}/")
        # QA hands it to Backend
        assert tester.patch(url, {"team_id": str(backend.id)}, format="json").data["team_id"] == str(backend.id)

        # the developer sees only the statuses they may set
        detail = developer.get(url).data
        allowed = set(detail["allowed_status_ids"])
        assert statuses["In Progress"]["id"] in allowed and deployed["id"] in allowed
        assert statuses["Passed"]["id"] not in allowed
        assert tester.patch(url, {"status_id": statuses["In Progress"]["id"]}, format="json").status_code == 403
        assert developer.patch(url, {"status_id": statuses["In Progress"]["id"]}, format="json").status_code == 200
        assert developer.patch(url, {"status_id": deployed["id"]}, format="json").status_code == 200
        assert developer.patch(url, {"status_id": statuses["Passed"]["id"]}, format="json").status_code == 403
        # QA retests and passes it; then only QA may touch it
        assert tester.patch(url, {"status_id": statuses["Passed"]["id"]}, format="json").status_code == 200
        assert developer.get(url).data["can_change"] is False
        assert developer.patch(url, {"name": "Edited"}, format="json").status_code == 403
        assert tester.patch(url, {"name": "Edited"}, format="json").status_code == 200
        # admins may always
        assert session_client.patch(url, {"status_id": statuses["In Progress"]["id"]}, format="json").status_code == 200


class TestPlatforms:
    @pytest.mark.django_db
    def test_a_run_for_each_platform(self, session_client, workspace, project, members, no_activity):
        module = make_module(project)
        service = make_service(project, module=module)
        make_case(service, 1)
        body = {
            "module_id": str(module.id),
            "name": "Regression 8",
            "services": [{"service_id": str(service.id), "assigned_qa_ids": [str(members["qa"].id)]}],
        }
        bad = session_client.post(qa_url(workspace, project, "runs/"), {**body, "platforms": ["Fridge"]}, format="json")
        assert bad.status_code == 400
        made = session_client.post(
            qa_url(workspace, project, "runs/"), {**body, "platforms": ["Android", "iOS"]}, format="json"
        )
        assert made.status_code == 201, made.data
        assert [(r["name"], r["platform"]) for r in made.data["runs"]] == [
            ("Regression 8 · Android", "Android"),
            ("Regression 8 · iOS", "iOS"),
        ]
        assert all(r["counts"]["total"] == 1 for r in made.data["runs"])
        # without platforms: one run, as before
        single = session_client.post(qa_url(workspace, project, "runs/"), {**body, "name": "Smoke"}, format="json")
        assert single.status_code == 201 and single.data["platform"] == "" and len(single.data["runs"]) == 1


class TestIntake:
    @pytest.mark.django_db
    def test_send_accept_and_test(self, session_client, workspace, project, members, no_activity):
        from plane.db.models import GlobalTeamMember, State

        state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
        issue = Issue.objects.create(name="New login page", project=project, workspace=workspace, state=state)
        qa = qa_tracker(project)
        leads = GlobalTeam.objects.create(workspace=workspace, name="QA leads")
        GlobalTeamMember.objects.create(workspace=workspace, team=leads, member=members["qa"])
        session_client.patch(
            ws_url(workspace, f"trackers/{qa.id}/"),
            {"permissions": {"intake": {"view": [], "edit": [str(leads.id)]}}},
            format="json",
        )
        url = qa_url(workspace, project, "requests/")
        # any member sends a work item to QA; not twice while it is open
        sender = client_for(members["qa2"])
        sent = sender.post(
            url, {"issue_id": str(issue.id), "tracker_id": str(qa.id), "note": "Ready on QA"}, format="json"
        )
        assert sent.status_code == 201, sent.data
        assert sent.data["status"] == "pending" and sent.data["issue"]["name"] == "New login page"
        assert sender.post(url, {"issue_id": str(issue.id), "tracker_id": str(qa.id)}, format="json").status_code == 400
        detail = qa_url(workspace, project, f"requests/{sent.data['id']}/")
        # only the project's managers (and admins) decide the intake: the teamspace allowed to edit it no longer does
        module = make_module(project)
        service = make_service(project, module=module)
        accept = {"action": "accept", "module_id": str(module.id), "service_id": str(service.id),
                  "assigned_qa_id": str(members["qa2"].id), "due_date": "2026-12-20"}  # fmt: skip
        assert sender.patch(detail, accept, format="json").status_code == 403
        assert client_for(members["qa"]).patch(detail, accept, format="json").status_code == 403
        project.project_managers.add(members["qa"])
        accepted = client_for(members["qa"]).patch(detail, accept, format="json")
        assert accepted.status_code == 200, accepted.data
        assert accepted.data["status"] == "accepted" and accepted.data["module"]["name"] == module.name
        # its QA records the outcome
        done = sender.patch(detail, {"action": "done", "outcome": "failed", "note": "Crashes on iOS"}, format="json")
        assert done.status_code == 200 and done.data["status"] == "done" and done.data["outcome"] == "failed"
        # the work item's page lists it
        listed = session_client.get(url, {"issue": str(issue.id)}).data
        assert [r["outcome"] for r in listed] == ["failed"]
        trackers = client_for(members["qa"]).get(qa_url(workspace, project, "intake-trackers/")).data
        assert next(t for t in trackers if t["id"] == str(qa.id))["decides"] is True


class TestIntakeIntoARun:
    @pytest.mark.django_db
    def test_accepted_work_item_becomes_a_case_in_the_run(
        self, session_client, workspace, project, members, no_activity
    ):
        from openpyxl import load_workbook

        from plane.db.models import QaRequest, State

        state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
        issue = Issue.objects.create(name="Cash-out at agents", project=project, workspace=workspace, state=state)
        module = make_module(project)
        service = make_service(project, module=module)
        make_case(service, 1)
        run = session_client.post(
            qa_url(workspace, project, "runs/"),
            {"module_id": str(module.id), "name": "Sprint 13",
             "services": [{"service_id": str(service.id), "assigned_qa_ids": [str(members["qa"].id)]}]},
            format="json",
        ).data  # fmt: skip
        sent = session_client.post(
            qa_url(workspace, project, "requests/"),
            {"issue_id": str(issue.id), "tracker_id": str(qa_tracker(project).id), "note": "On QA env"},
            format="json",
        ).data
        detail = qa_url(workspace, project, f"requests/{sent['id']}/")
        # a tracker with test cases needs the service
        assert (
            session_client.patch(detail, {"action": "accept", "module_id": str(module.id)}, format="json").status_code
            == 400
        )
        accepted = session_client.patch(
            detail,
            {"action": "accept", "module_id": str(module.id), "service_id": str(service.id), "run_id": run["id"],
             "assigned_qa_id": str(members["qa2"].id)},
            format="json",
        )  # fmt: skip
        assert accepted.status_code == 200, accepted.data
        case = QaTestCase.objects.get(pk=accepted.data["case"]["id"])
        assert (
            case.title == "Cash-out at agents"
            and case.section.name == "From intake"
            and "On QA env" in case.description
        )
        result = QaTestResult.objects.get(run_id=run["id"], case=case)
        assert str(result.assigned_qa_id) == str(members["qa2"].id)
        # recording the case in the run completes the request
        recorded = session_client.patch(
            qa_url(workspace, project, f"runs/{run['id']}/results/{case.id}/"), {"result": "failed"}, format="json"
        )
        assert recorded.status_code == 200
        item = QaRequest.objects.get(pk=sent["id"])
        assert (item.status, item.outcome) == ("done", "failed")
        # the export (before and after testing) lists it under the service, in "From intake"
        for params in ({"module": str(module.id)}, {"run": run["id"]}):
            blob = session_client.get(qa_url(workspace, project, "export/"), params)
            assert blob.status_code == 200
            book = load_workbook(
                io.BytesIO(b"".join(blob.streaming_content) if hasattr(blob, "streaming_content") else blob.content)
            )
            cells = [str(c.value) for sheet in book.worksheets for row in sheet.iter_rows() for c in row if c.value]
            assert "From intake" in cells and "Cash-out at agents" in cells


class TestCreateAtAStatus:
    @pytest.mark.django_db
    def test_a_new_issue_starts_at_a_status_its_reporter_may_set(self, session_client, workspace, project, members):
        from plane.db.models import GlobalTeamMember

        qa_team = GlobalTeam.objects.create(workspace=workspace, name="QA")
        GlobalTeamMember.objects.create(workspace=workspace, team=qa_team, member=members["qa"])
        statuses = {s["name"]: s for s in session_client.get(ws_url(workspace, "defect-statuses/")).data}
        session_client.patch(
            ws_url(workspace, f"defect-statuses/{statuses['Blocked']['id']}/"),
            {"set_team_ids": [str(qa_team.id)]},
            format="json",
        )
        body = {"name": "Crash", "priority": "high", "status_id": statuses["Blocked"]["id"]}
        url = qa_url(workspace, project, "bugs/")
        made = client_for(members["qa"]).post(url, body, format="json")
        assert made.status_code == 201 and made.data["status"]["name"] == "Blocked"
        assert client_for(members["qa2"]).post(url, body, format="json").status_code == 403
        # without one it starts at the default
        plain = client_for(members["qa2"]).post(url, {"name": "Typo", "priority": "low"}, format="json")
        assert plain.data["status"]["name"] == "Open"


class TestImageEvidence:
    @pytest.mark.django_db
    def test_images_on_bugs_and_results(self, session_client, workspace, project, members, no_activity):
        from plane.db.models import FileAsset

        def image(size=1000, kind="image/png", uploaded=True):
            return FileAsset.objects.create(
                asset="shot.png",
                attributes={"name": "shot.png", "type": kind, "size": size},
                entity_type="QA_EVIDENCE",
                project=project,
                workspace=workspace,
                is_uploaded=uploaded,
            )

        url = qa_url(workspace, project, "bugs/")
        body = {"name": "Crash", "priority": "high"}
        made = session_client.post(url, {**body, "evidence_asset_ids": [str(image().id)]}, format="json")
        assert made.status_code == 201, made.data
        assert [e["kind"] for e in made.data["evidence"]] == ["image"]
        assert made.data["evidence"][0]["image_url"].endswith(f"{made.data['evidence'][0]['asset_id']}/")
        # too big, not uploaded, or not an image
        for bad in (image(size=50 * 1024 * 1024), image(uploaded=False), image(kind="application/pdf")):
            assert (
                session_client.post(url, {**body, "evidence_asset_ids": [str(bad.id)]}, format="json").status_code
                == 400
            )
        # on a failed case's result
        service, case, run, result = failed_case(project)
        added = session_client.post(
            qa_url(workspace, project, f"runs/{run.id}/results/{case.id}/evidence/"),
            {"asset_id": str(image().id)},
            format="json",
        )
        assert added.status_code == 201 and added.data["kind"] == "image"
