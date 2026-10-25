"""Work item lists page by page: bad page sizes and cursors are refused, pages move both ways, groups by labels."""

from unittest import mock

import pytest
from rest_framework.test import APIClient

from plane.db.models import Issue, IssueAssignee, IssueLabel, Label, Project, ProjectMember, State


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Pages", identifier="PGS", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    bug = Label.objects.create(name="bug", project=project, workspace=workspace)
    ui = Label.objects.create(name="ui", project=project, workspace=workspace)
    issues = [Issue.objects.create(name=f"Item {n}", project=project, state=state) for n in range(5)]
    IssueLabel.objects.create(issue=issues[0], label=bug, project=project, workspace=workspace)
    IssueLabel.objects.create(issue=issues[0], label=ui, project=project, workspace=workspace)
    IssueLabel.objects.create(issue=issues[1], label=ui, project=project, workspace=workspace)
    IssueAssignee.objects.create(issue=issues[2], assignee=create_user, project=project, workspace=workspace)
    client = APIClient()
    client.force_authenticate(user=create_user)
    return {
        "client": client,
        "issues": issues,
        "labels": (bug, ui),
        "url": f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/",
    }


@pytest.fixture(autouse=True)
def quiet():
    with mock.patch("plane.app.views.issue.base.recent_visited_task.delay"):
        yield


@pytest.mark.contract
class TestPaging:
    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "params",
        [{"per_page": "lots"}, {"per_page": 5000}, {"cursor": "bad"}, {"cursor": "2:x:0"}, {"cursor": "2:-1:0"}],
    )
    def test_bad_pages_are_refused(self, setup, params):
        assert setup["client"].get(setup["url"], params).status_code == 400

    @pytest.mark.django_db
    def test_pages_forward_and_back(self, setup):
        client, url = setup["client"], setup["url"]
        first = client.get(url, {"per_page": 2, "cursor": "2:0:0"}).data
        assert len(first["results"]) == 2 and first["next_page_results"] is True
        second = client.get(url, {"per_page": 2, "cursor": first["next_cursor"]}).data
        assert {r["id"] for r in second["results"]}.isdisjoint({r["id"] for r in first["results"]})
        back = client.get(url, {"per_page": 2, "cursor": second["prev_cursor"]}).data
        assert back["results"]

    @pytest.mark.django_db
    def test_grouped_by_labels_and_sub_grouped(self, setup):
        client, url = setup["client"], setup["url"]
        bug, ui = setup["labels"]
        grouped = client.get(url, {"group_by": "labels__id", "per_page": 10, "cursor": "10:0:0"})
        assert grouped.status_code == 200, grouped.data
        results = grouped.data["results"]
        assert results[str(ui.id)]["total_results"] == 2 and results[str(bug.id)]["total_results"] == 1
        item = next(r for r in results[str(bug.id)]["results"] if r["id"] == setup["issues"][0].id)
        assert sorted(map(str, item["label_ids"])) == sorted([str(bug.id), str(ui.id)])
        sub = client.get(
            url, {"group_by": "labels__id", "sub_group_by": "assignees__id", "per_page": 10, "cursor": "10:0:0"}
        )
        assert sub.status_code == 200, sub.data
        assert str(ui.id) in sub.data["results"]
        paged_sub = client.get(url, {"group_by": "priority", "sub_group_by": "state_id", "cursor": "10:1:0"})
        assert paged_sub.status_code == 200
