"""Work items with `?expand=`: related people, labels, links and sub-items come back in full; unknown names ignored."""

from unittest import mock

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    FileAsset,
    Issue,
    IssueAssignee,
    IssueLabel,
    IssueLink,
    IssueRelation,
    Label,
    Project,
    ProjectMember,
    State,
)


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Expand", identifier="EXP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    parent = Issue.objects.create(name="Epic-ish parent", project=project, state=state)
    issue = Issue.objects.create(name="Child", project=project, state=state, parent=parent)
    Issue.objects.create(name="Grandchild", project=project, state=state, parent=issue)
    label = Label.objects.create(name="bug", project=project, workspace=workspace)
    IssueLabel.objects.create(issue=issue, label=label, project=project, workspace=workspace)
    IssueAssignee.objects.create(issue=issue, assignee=create_user, project=project, workspace=workspace)
    IssueLink.objects.create(
        issue=issue, url="https://example.com/spec", title="Spec", project=project, workspace=workspace
    )
    FileAsset.objects.create(
        attributes={"name": "spec.pdf"},
        asset="spec.pdf",
        workspace=workspace,
        project=project,
        issue=issue,
        entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        is_uploaded=True,
    )
    client = APIClient()
    client.force_authenticate(user=create_user)
    return {"client": client, "project": project, "issue": issue, "parent": parent, "workspace": workspace}


@pytest.mark.contract
class TestExpand:
    @pytest.mark.django_db
    def test_detail_expands_related_records(self, setup):
        url = f"/api/workspaces/{setup['workspace'].slug}/projects/{setup['project'].id}/issues/{setup['issue'].id}/"
        expand = "state,parent,assignees,labels,project,issue_link,sub_issues,issue_attachments,nothing"
        with mock.patch("plane.app.views.issue.base.recent_visited_task.delay"):
            response = setup["client"].get(url, {"expand": expand})
        assert response.status_code == 200, response.data
        data = response.data
        assert data["state"]["name"] == "Todo"
        assert str(data["parent"]["id"]) == str(setup["parent"].id)
        assert [a["display_name"] for a in data["assignees"]]
        assert [label["name"] for label in data["labels"]] == ["bug"]
        assert data["project"]["identifier"] == "EXP"
        text = str(data)
        assert "https://example.com/spec" in text and "spec.pdf" in text
        assert [str(item["id"]) for item in data["sub_issues"]] == [str(Issue.objects.get(name="Grandchild").id)]
        assert "nothing" not in data

    @pytest.mark.django_db
    def test_list_expands_relations_both_ways(self, setup):
        IssueRelation.objects.create(
            issue=setup["issue"],
            related_issue=setup["parent"],
            relation_type="relates_to",
            project=setup["project"],
            workspace=setup["workspace"],
        )
        url = f"/api/workspaces/{setup['workspace'].slug}/projects/{setup['project'].id}/issues-detail/"
        response = setup["client"].get(url, {"expand": "issue_relation,issue_related"})
        assert response.status_code == 200, response.data
        rows = {row["name"]: row for row in response.data["results"]}
        assert [r["name"] for r in rows["Child"]["issue_relation"]] == ["Epic-ish parent"]
        assert [r["name"] for r in rows["Epic-ish parent"]["issue_related"]] == ["Child"]
