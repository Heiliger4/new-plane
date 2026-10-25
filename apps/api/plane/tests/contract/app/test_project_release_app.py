"""Contract tests for project releases (docs/features/project-releases)."""

from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.bgtasks.release_task import process_release_shipped
from plane.db.models import (
    DeveloperPointLedger,
    DeveloperPointRule,
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Project,
    ProjectMember,
    ProjectRelease,
    ProjectReleaseIssue,
    State,
    User,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def synchronous_tasks():
    """Run the release task inline and silence unrelated background tasks that need a broker."""
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.time_tracking_signals.enqueue"),
        mock.patch.object(process_release_shipped, "delay", side_effect=lambda *args: process_release_shipped(*args)),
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


def make_project(workspace, user, identifier):
    project = Project.objects.create(
        name=f"Project {identifier}", identifier=identifier, workspace=workspace, created_by=user, release_view=True
    )
    ProjectMember.objects.create(project=project, member=user, role=20, is_active=True)
    return project


@pytest.fixture
def project(db, workspace, create_user):
    return make_project(workspace, create_user, "REL")


@pytest.fixture
def other_project(db, workspace, create_user):
    return make_project(workspace, create_user, "OTH")


@pytest.fixture
def members(db, workspace, project):
    result = {}
    for key, role in [("dev", 15), ("dev2", 15), ("guest", 5)]:
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
        result[key] = user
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


def releases_url(workspace, project, suffix=""):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/releases/{suffix}"


def make_release(project, **kwargs):
    return ProjectRelease.objects.create(project=project, name=kwargs.pop("name", "v1.0.0"), **kwargs)


@pytest.mark.contract
class TestReleaseCrud:
    @pytest.mark.django_db
    def test_create_and_list(self, session_client, workspace, project, members):
        label = Label.objects.create(workspace=workspace, project=project, name="Mobile")
        response = session_client.post(
            releases_url(workspace, project),
            {
                "name": "v2.3.0 Release",
                "tag": "v2.3.0",
                "lead_id": str(members["dev"].id),
                "label_ids": [str(label.id)],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["status"] == "unreleased"
        assert response.data["label_ids"] == [str(label.id)]
        assert response.data["lead_id"] == str(members["dev"].id)

        listing = session_client.get(releases_url(workspace, project))
        assert [release["name"] for release in listing.data] == ["v2.3.0 Release"]

    @pytest.mark.django_db
    def test_name_is_unique_within_project(self, session_client, workspace, project, other_project):
        make_release(project, name="v1.0.0")
        duplicate = session_client.post(releases_url(workspace, project), {"name": "V1.0.0"}, format="json")
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        elsewhere = session_client.post(releases_url(workspace, other_project), {"name": "v1.0.0"}, format="json")
        assert elsewhere.status_code == status.HTTP_201_CREATED

    @pytest.mark.django_db
    def test_labels_must_belong_to_project(self, session_client, workspace, project, other_project):
        foreign = Label.objects.create(workspace=workspace, project=other_project, name="Foreign")
        response = session_client.post(
            releases_url(workspace, project), {"name": "v1", "label_ids": [str(foreign.id)]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_feature_toggle_gates_the_api(self, session_client, workspace, project):
        project.release_view = False
        project.save()
        assert session_client.get(releases_url(workspace, project)).status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_release_from_another_project_is_not_found(self, session_client, workspace, project, other_project):
        release = make_release(other_project)
        response = session_client.get(releases_url(workspace, project, f"{release.id}/"))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_shipping_records_the_actual_date(self, session_client, workspace, project):
        release = make_release(project)
        url = releases_url(workspace, project, f"{release.id}/")
        response = session_client.patch(url, {"status": "released"}, format="json")
        assert response.data["actual_date"] == timezone.now().date()
        response = session_client.patch(url, {"status": "unreleased"}, format="json")
        assert response.data["actual_date"] is None


@pytest.mark.contract
class TestReleasePermissions:
    @pytest.mark.django_db
    def test_members_create_and_edit_but_only_admins_delete(self, session_client, workspace, project, members):
        dev = client_for(members["dev"])
        created = dev.post(releases_url(workspace, project), {"name": "v1"}, format="json")
        assert created.status_code == status.HTTP_201_CREATED
        url = releases_url(workspace, project, f"{created.data['id']}/")
        assert dev.patch(url, {"tag": "v1.0"}, format="json").status_code == status.HTTP_200_OK
        assert dev.delete(url).status_code == status.HTTP_403_FORBIDDEN
        assert session_client.delete(url).status_code == status.HTTP_204_NO_CONTENT
        assert not ProjectRelease.objects.filter(pk=created.data["id"]).exists()

    @pytest.mark.django_db
    def test_guests_read_shipped_releases_only(self, workspace, project, members):
        make_release(project, name="draft")
        shipped = make_release(project, name="shipped", status="released")
        guest = client_for(members["guest"])
        assert [release["name"] for release in guest.get(releases_url(workspace, project)).data] == ["shipped"]
        assert guest.post(releases_url(workspace, project), {"name": "x"}, format="json").status_code == 403
        assert (
            guest.patch(releases_url(workspace, project, f"{shipped.id}/changelog/"), {"changelog_html": "<p>x</p>"})
        ).status_code == 403
        assert guest.get(releases_url(workspace, project, f"{shipped.id}/changelog/")).status_code == 200


@pytest.mark.contract
class TestReleaseScope:
    @pytest.mark.django_db
    def test_scope_only_accepts_work_items_from_the_project(
        self, session_client, workspace, project, other_project, states
    ):
        release = make_release(project)
        mine = make_issue(project, states["started"])
        other_state = State.objects.create(name="Todo", project=other_project, workspace=workspace, group="unstarted")
        foreign = make_issue(other_project, other_state)
        url = releases_url(workspace, project, f"{release.id}/issues/")

        rejected = session_client.post(url, {"issue_ids": [str(mine.id), str(foreign.id)]}, format="json")
        assert rejected.status_code == status.HTTP_400_BAD_REQUEST
        assert not ProjectReleaseIssue.objects.filter(release=release).exists()

        accepted = session_client.post(url, {"issue_ids": [str(mine.id)]}, format="json")
        assert accepted.status_code == status.HTTP_200_OK
        assert [row["id"] for row in session_client.get(url).data] == [mine.id]

    @pytest.mark.django_db
    def test_progress_follows_state_groups(self, session_client, workspace, project, states):
        release = make_release(project)
        issues = [
            make_issue(project, states["completed"]),
            make_issue(project, states["completed"]),
            make_issue(project, states["started"]),
            make_issue(project, states["cancelled"]),
        ]
        for issue in issues:
            ProjectReleaseIssue.objects.create(release=release, issue=issue, project=project)

        detail = session_client.get(releases_url(workspace, project, f"{release.id}/")).data
        assert (detail["total_issues"], detail["completed_issues"], detail["pending_issues"]) == (4, 2, 1)
        assert detail["cancelled_issues"] == 1
        assert detail["progress"] == 50

        issues[2].state = states["completed"]
        issues[2].save()
        assert session_client.get(releases_url(workspace, project, f"{release.id}/")).data["progress"] == 75

    @pytest.mark.django_db
    def test_unlinking_keeps_the_work_item(self, session_client, workspace, project, states):
        release = make_release(project)
        issue = make_issue(project, states["started"])
        ProjectReleaseIssue.objects.create(release=release, issue=issue, project=project)
        response = session_client.delete(releases_url(workspace, project, f"{release.id}/issues/{issue.id}/"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["total_issues"] == 0
        assert Issue.objects.filter(pk=issue.pk).exists()

    @pytest.mark.django_db
    def test_work_item_can_belong_to_several_releases(self, session_client, workspace, project, other_project, states):
        patch, major = make_release(project, name="v1.2.1"), make_release(project, name="v2.0.0")
        foreign = make_release(other_project, name="v9")
        issue = make_issue(project, states["started"])
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/releases/"

        response = session_client.post(url, {"release_ids": [str(patch.id), str(major.id)]}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert sorted(session_client.get(url).data["release_ids"]) == sorted([str(patch.id), str(major.id)])
        assert session_client.post(url, {"release_ids": [str(foreign.id)]}, format="json").status_code == 400

        issue_map = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/release-issues/").data
        assert sorted(issue_map[str(issue.id)]) == sorted([str(patch.id), str(major.id)])

        session_client.post(url, {"release_ids": [str(major.id)]}, format="json")
        assert session_client.get(url).data["release_ids"] == [str(major.id)]


@pytest.mark.contract
class TestReleaseChangelog:
    @pytest.mark.django_db
    def test_changelog_saves_and_is_sanitised(self, session_client, workspace, project):
        release = make_release(project)
        url = releases_url(workspace, project, f"{release.id}/changelog/")
        response = session_client.patch(
            url, {"changelog_html": "<h2>What's new</h2><script>alert(1)</script>"}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        release.refresh_from_db()
        assert "<h2>" in release.changelog_html
        assert "<script>" not in release.changelog_html


@pytest.mark.contract
class TestZeroBugReleasePoints:
    @pytest.fixture
    def rule(self, workspace):
        return DeveloperPointRule.objects.create(
            workspace=workspace, name="Clean release", trigger_event="ZERO_BUGS_IN_RELEASE", points_delta=50
        )

    @pytest.mark.django_db
    def test_shipping_a_clean_release_awards_points_once(
        self, django_capture_on_commit_callbacks, session_client, workspace, project, members, states, rule
    ):
        release = make_release(project)
        done = make_issue(project, states["completed"], [members["dev"]])
        dropped = make_issue(project, states["cancelled"], [members["dev2"]])
        for issue in (done, dropped):
            ProjectReleaseIssue.objects.create(release=release, issue=issue, project=project)

        url = releases_url(workspace, project, f"{release.id}/")
        with django_capture_on_commit_callbacks(execute=True):
            session_client.patch(url, {"status": "released"}, format="json")
        entries = DeveloperPointLedger.objects.filter(trigger_event="ZERO_BUGS_IN_RELEASE")
        assert list(entries.values_list("developer_id", flat=True)) == [members["dev"].id]
        assert entries.get().points_awarded == 50

        # Reopening and shipping again never awards the same release twice.
        with django_capture_on_commit_callbacks(execute=True):
            session_client.patch(url, {"status": "unreleased"}, format="json")
            session_client.patch(url, {"status": "released"}, format="json")
        assert DeveloperPointLedger.objects.filter(trigger_event="ZERO_BUGS_IN_RELEASE").count() == 1

    @pytest.mark.django_db
    def test_bug_against_scope_blocks_the_award(
        self, django_capture_on_commit_callbacks, session_client, workspace, project, members, states, rule
    ):
        release = make_release(project)
        done = make_issue(project, states["completed"], [members["dev"]])
        ProjectReleaseIssue.objects.create(release=release, issue=done, project=project)
        label = Label.objects.create(workspace=workspace, project=project, name="Bug")
        bug = make_issue(project, states["backlog"], parent=done)
        IssueLabel.objects.create(issue=bug, label=label, project=project)

        with django_capture_on_commit_callbacks(execute=True):
            session_client.patch(
                releases_url(workspace, project, f"{release.id}/"), {"status": "released"}, format="json"
            )
        assert not DeveloperPointLedger.objects.filter(trigger_event="ZERO_BUGS_IN_RELEASE").exists()


@pytest.mark.contract
class TestReleaseEdits:
    @pytest.mark.django_db
    def test_a_shipped_release_gets_its_date_and_labels_and_lead_can_change(
        self, session_client, workspace, project, members
    ):
        mobile = Label.objects.create(workspace=workspace, project=project, name="Mobile")
        web = Label.objects.create(workspace=workspace, project=project, name="Web")
        created = session_client.post(
            releases_url(workspace, project),
            {"name": "v3", "status": "released", "label_ids": [str(mobile.id)]},
            format="json",
        )
        assert created.status_code == 201, created.data
        assert created.data["actual_date"] == timezone.now().date()
        url = releases_url(workspace, project, f"{created.data['id']}/")
        changed = session_client.patch(
            url, {"label_ids": [str(web.id)], "lead_id": str(members["dev2"].id)}, format="json"
        )
        assert changed.status_code == 200, changed.data
        assert changed.data["label_ids"] == [str(web.id)] and changed.data["lead_id"] == str(members["dev2"].id)

    @pytest.mark.django_db
    def test_bad_scope_and_release_lists(self, session_client, workspace, project, states):
        release = make_release(project)
        scope = releases_url(workspace, project, f"{release.id}/issues/")
        assert session_client.post(scope, {"issue_ids": []}, format="json").status_code == 400
        assert session_client.post(scope, {"issue_ids": "x"}, format="json").status_code == 400
        assert session_client.post(scope, {"issue_ids": ["not-an-id"]}, format="json").status_code == 400
        issue = make_issue(project, states["started"])
        work_item = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/"
        assert (
            session_client.post(f"{work_item}{uuid4()}/releases/", {"release_ids": []}, format="json").status_code
            == 404
        )
        assert (
            session_client.post(f"{work_item}{issue.id}/releases/", {"release_ids": "x"}, format="json").status_code
            == 400
        )
        assert (
            session_client.post(
                f"{work_item}{issue.id}/releases/", {"release_ids": ["not-an-id"]}, format="json"
            ).status_code
            == 400
        )
