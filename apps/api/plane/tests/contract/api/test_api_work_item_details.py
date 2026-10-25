"""
Public API work items in detail: search (guests see only what they may), imports that already exist, links,
comments, labels, attachments and activity that isn't there.
"""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import (
    FileAsset,
    Issue,
    IssueComment,
    IssueLink,
    Label,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def quiet():
    cache.clear()
    with (
        mock.patch("plane.api.views.issue.issue_activity.delay"),
        mock.patch("plane.api.views.issue.model_activity.delay"),
        mock.patch("plane.api.views.issue.crawl_work_item_link_title.delay"),
    ):
        yield
    cache.clear()


def person(workspace, project, role):
    uid = uuid4().hex[:6]
    user = User.objects.create(email=f"wd-{uid}@eaglelionsystems.com", username=f"wd_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Payroll", identifier="PAY", workspace=workspace, created_by=create_user, guest_view_all_features=False
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    guest_user, guest = person(workspace, project, 5)
    secret = Issue.objects.create(name="Salary review", project=project, state=state)
    own = Issue.objects.create(name="Salary question", project=project, state=state)
    Issue.objects.filter(pk=own.pk).update(created_by=guest_user)
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    return {
        "workspace": workspace,
        "project": project,
        "state": state,
        "admin": admin,
        "guest": guest,
        "secret": secret,
        "base": f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}",
        "ws": f"/api/v1/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestSearch:
    @pytest.mark.django_db
    def test_guests_find_only_their_own(self, setup):
        url = f"{setup['ws']}/work-items/search/"
        everything = str(setup["admin"].get(url, {"search": "salary"}).data)
        assert "Salary review" in everything and "Salary question" in everything
        guest = str(setup["guest"].get(url, {"search": "salary"}).data)
        assert "Salary question" in guest and "Salary review" not in guest
        by_number = setup["admin"].get(
            url, {"search": str(setup["secret"].sequence_id), "project_id": str(setup["project"].id)}
        )
        assert "Salary review" in str(by_number.data)
        assert setup["admin"].get(url).data == {"issues": []}

    @pytest.mark.django_db
    def test_the_apps_global_search_too(self, setup, workspace):
        url = f"/api/workspaces/{workspace.slug}/search/"
        params = {"search": "salary", "entities": "issue"}
        guest = APIClient()
        guest.force_authenticate(user=User.objects.get(email__startswith="wd-"))
        found = str(guest.get(url, params).data)
        assert "Salary question" in found and "Salary review" not in found


@pytest.mark.contract
class TestImportsAndDetails:
    @pytest.mark.django_db
    def test_lists_reject_unsupported_filters_and_find_by_external_id(self, setup):
        url = f"{setup['base']}/work-items/"
        assert setup["admin"].get(url, {"filters": "{}"}).status_code == 400
        Issue.objects.filter(pk=setup["secret"].pk).update(external_id="J-9", external_source="jira")
        found = setup["admin"].get(url, {"external_id": "J-9", "external_source": "jira"})
        assert found.status_code == 200 and found.data["name"] == "Salary review"

    @pytest.mark.django_db
    def test_external_ids_stay_unique(self, setup):
        url = f"{setup['base']}/work-items/"
        other = Issue.objects.create(name="Other", project=setup["project"], state=setup["state"])
        Issue.objects.filter(pk=other.pk).update(external_id="J-1", external_source="jira")
        clash = setup["admin"].patch(
            f"{url}{setup['secret'].id}/", {"external_id": "J-1", "external_source": "jira"}, format="json"
        )
        assert clash.status_code == 409

    @pytest.mark.django_db
    def test_links(self, setup):
        url = f"{setup['base']}/work-items/{setup['secret'].id}/links/"
        assert setup["admin"].post(url, {"url": "not a url"}, format="json").status_code == 400
        created = setup["admin"].post(url, {"url": "https://example.com/spec"}, format="json")
        assert created.status_code == 201
        assert "https://example.com/spec" in str(setup["admin"].get(url).data)
        link_id = created.data["id"]
        for bad in ("nope", "javascript:alert(document.cookie)"):
            assert setup["admin"].patch(f"{url}{link_id}/", {"url": bad}, format="json").status_code == 400
        # a link can't be moved onto another work item
        other = Issue.objects.create(name="Other", project=setup["project"], state=setup["state"])
        moved = setup["admin"].patch(f"{url}{link_id}/", {"title": "Spec", "issue_id": str(other.id)}, format="json")
        assert moved.status_code == 200
        link = IssueLink.objects.get(pk=link_id)
        assert link.url == "https://example.com/spec" and link.issue_id == setup["secret"].id and link.title == "Spec"

    @pytest.mark.django_db
    def test_comments(self, setup):
        url = f"{setup['base']}/work-items/{setup['secret'].id}/comments/"
        body = {"comment_html": "<p>Imported</p>", "external_id": "C-1", "external_source": "jira"}
        first = setup["admin"].post(url, body, format="json")
        assert first.status_code == 201
        assert setup["admin"].post(url, body, format="json").status_code == 409
        second = setup["admin"].post(url, {**body, "external_id": "C-2"}, format="json").data
        clash = setup["admin"].patch(
            f"{url}{second['id']}/", {"external_id": "C-1", "external_source": "jira"}, format="json"
        )
        assert clash.status_code == 409
        assert IssueComment.objects.filter(external_id="C-1").count() == 1

    @pytest.mark.django_db
    def test_labels(self, setup):
        url = f"{setup['base']}/labels/"
        assert setup["admin"].post(url, {"name": "bug"}, format="json").status_code == 201
        assert setup["admin"].post(url, {"name": "bug"}, format="json").status_code == 409
        imported = setup["admin"].post(
            url, {"name": "ui", "external_id": "L-1", "external_source": "jira"}, format="json"
        )
        assert imported.status_code == 201
        again = setup["admin"].post(url, {"name": "ux", "external_id": "L-1", "external_source": "jira"}, format="json")
        assert again.status_code == 409
        bug = Label.objects.get(project=setup["project"], name="bug")
        clash = setup["admin"].patch(
            f"{url}{bug.id}/", {"external_id": "L-1", "external_source": "jira"}, format="json"
        )
        assert clash.status_code == 409

    @pytest.mark.django_db
    def test_attachments_and_missing_activity(self, setup):
        url = f"{setup['base']}/work-items/{setup['secret'].id}/attachments/"
        assert setup["admin"].post(url, {"type": "application/pdf"}, format="json").status_code == 400
        bad_type = {"name": "a.exe", "size": 10, "type": "application/x-msdownload"}
        assert setup["admin"].post(url, bad_type, format="json").status_code == 400
        pending = FileAsset.objects.create(
            attributes={"name": "p.pdf"},
            asset="p.pdf",
            workspace=setup["workspace"],
            project=setup["project"],
            issue=setup["secret"],
            entity_type="ISSUE_ATTACHMENT",
            external_id="A-1",
            external_source="jira",
        )
        duplicate = {
            "name": "p.pdf",
            "size": 10,
            "type": "application/pdf",
            "external_id": "A-1",
            "external_source": "jira",
        }
        assert setup["admin"].post(url, duplicate, format="json").status_code == 409
        assert setup["admin"].get(f"{url}{pending.id}/").status_code == 400  # not uploaded yet
        activity = f"{setup['base']}/work-items/{setup['secret'].id}/activities/{uuid4()}/"
        assert setup["admin"].get(activity).status_code == 404
