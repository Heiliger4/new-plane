"""
Public API: importing by external id, who a record is attributed to (only admins may keep an
imported author), and work item relations of every type.
"""

from datetime import datetime, timezone as dt_timezone
from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import Issue, IssueComment, IssueLink, IssueRelation, Project, ProjectMember, State, User
from plane.db.models import WorkspaceMember

OLD = datetime(2024, 3, 1, 9, 0, tzinfo=dt_timezone.utc)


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


def person(workspace, project=None, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"im-{uid}@eaglelionsystems.com", username=f"im_{uid}", first_name="I")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Imp", identifier="IMP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    member_user, member = person(workspace, project)
    colleague, _ = person(workspace, project)
    return {
        "workspace": workspace,
        "project": project,
        "admin_user": create_user,
        "admin": admin,
        "member_user": member_user,
        "member": member,
        "colleague": colleague,
        "base": f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}",
    }


@pytest.mark.contract
class TestImportByExternalId:
    @pytest.mark.django_db
    def test_an_external_id_is_imported_once(self, setup):
        url = f"{setup['base']}/issues/"
        body = {"name": "From Jira", "external_id": "JIRA-1", "external_source": "jira"}
        assert setup["admin"].post(url, body, format="json").status_code == 201
        again = setup["admin"].post(url, body, format="json")
        assert again.status_code == 409
        assert Issue.objects.filter(external_id="JIRA-1").count() == 1

    @pytest.mark.django_db
    def test_admins_may_keep_the_original_author_and_time(self, setup):
        body = {"name": "Imported", "created_by": str(setup["colleague"].id), "created_at": OLD.isoformat()}
        created = setup["admin"].post(f"{setup['base']}/issues/", body, format="json")
        assert created.status_code == 201, created.data
        issue = Issue.objects.get(pk=created.data["id"])
        assert issue.created_by_id == setup["colleague"].id and issue.created_at == OLD

    @pytest.mark.django_db
    def test_nobody_else_can_attribute_records_to_someone_else(self, setup):
        spoof = {"created_by": str(setup["colleague"].id), "created_at": OLD.isoformat()}
        created = setup["member"].post(f"{setup['base']}/issues/", {"name": "Posted", **spoof}, format="json")
        assert created.status_code == 201, created.data
        issue = Issue.objects.get(pk=created.data["id"])
        assert issue.created_by_id == setup["member_user"].id and issue.created_at != OLD

        comment = setup["member"].post(
            f"{setup['base']}/issues/{issue.id}/comments/", {"comment_html": "<p>hi</p>", **spoof}, format="json"
        )
        assert comment.status_code == 201, comment.data
        stored = IssueComment.objects.get(pk=comment.data["id"])
        assert stored.created_by_id == setup["member_user"].id and stored.actor_id == setup["member_user"].id

        link = setup["member"].post(
            f"{setup['base']}/issues/{issue.id}/links/", {"url": "https://example.com/x", **spoof}, format="json"
        )
        assert link.status_code == 201, link.data
        assert IssueLink.objects.get(pk=link.data["id"]).created_by_id == setup["member_user"].id

    @pytest.mark.django_db
    def test_admins_cannot_attribute_records_to_outsiders(self, setup):
        outsider = User.objects.create(email="x@elsewhere.test", username="x_elsewhere")
        created = setup["admin"].post(
            f"{setup['base']}/issues/", {"name": "Odd", "created_by": str(outsider.id)}, format="json"
        )
        assert Issue.objects.get(pk=created.data["id"]).created_by_id == setup["admin_user"].id


@pytest.mark.contract
class TestRelations:
    @pytest.mark.django_db
    def test_every_relation_type_reads_back_from_both_sides(self, setup):
        state = State.objects.get(project=setup["project"])
        main, *others = [Issue.objects.create(name=f"W{n}", project=setup["project"], state=state) for n in range(8)]
        url = f"{setup['base']}/work-items/{main.id}/relations/"
        kinds = ["blocking", "blocked_by", "duplicate", "relates_to", "start_before", "start_after", "finish_before"]
        for kind, other in zip(kinds, others):
            response = setup["member"].post(url, {"relation_type": kind, "issues": [str(other.id)]}, format="json")
            assert response.status_code == 201, (kind, response.data)
        listed = setup["member"].get(url)
        assert listed.status_code == 200
        for kind in (
            "blocking",
            "blocked_by",
            "duplicate",
            "relates_to",
            "start_before",
            "start_after",
            "finish_before",
        ):
            assert listed.data[kind], kind
        # the other side sees the mirrored relation
        mirror = setup["member"].get(f"{setup['base']}/work-items/{others[0].id}/relations/").data
        assert [r["issue_id"] for r in mirror["blocked_by"]] == [str(main.id)]

    @pytest.mark.django_db
    def test_a_work_item_from_another_project_is_refused(self, setup):
        other = Project.objects.create(name="Other", identifier="OTH", workspace=setup["workspace"])
        other_state = State.objects.create(name="T", project=other, workspace=setup["workspace"], group="unstarted")
        foreign = Issue.objects.create(name="Theirs", project=other, state=other_state)
        mine = Issue.objects.create(
            name="Mine", project=setup["project"], state=State.objects.get(project=setup["project"])
        )
        url = f"{setup['base']}/work-items/{foreign.id}/relations/"
        response = setup["member"].post(url, {"relation_type": "relates_to", "issues": [str(mine.id)]}, format="json")
        assert response.status_code == 404
        assert not IssueRelation.objects.filter(issue=foreign).exists()
        bad = setup["member"].post(
            f"{setup['base']}/work-items/{mine.id}/relations/", {"relation_type": "nope", "issues": []}, format="json"
        )
        assert bad.status_code == 400
