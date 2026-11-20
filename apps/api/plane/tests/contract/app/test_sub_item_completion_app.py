"""A work item can't be marked Done while work under it is open; lists show its sub-work items as done/total."""

import json
from unittest import mock

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, State


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Fast Taxi", identifier="TAXI", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(db, project):
    made = {}
    for name, group in (
        ("Todo", "unstarted"),
        ("In Progress", "started"),
        ("On QA", "started"),
        ("Done", "completed"),
        ("Cancelled", "cancelled"),
    ):
        made[name] = State.objects.create(
            name=name, group=group, project=project, workspace=project.workspace, default=name == "Todo"
        )
    return made


def make(project, state, name, parent=None):
    return Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state, parent=parent)


def label(issue):
    return f"{issue.project.identifier}-{issue.sequence_id}"


@pytest.fixture
def tree(project, states):
    """BE : Dispatch Service with two sub-work items: one done, one in progress."""
    parent = make(project, states["In Progress"], "BE : Dispatch Service")
    done = make(project, states["Done"], "Ranking & Sequential Offer Queue", parent)
    open_item = make(project, states["In Progress"], "Re-Matching & Pre-Assignment Modules", parent)
    return {"parent": parent, "done": done, "open": open_item}


def issue_url(project, pk=None):
    base = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/"
    return f"{base}{pk}/" if pk else base


@pytest.mark.contract
class TestParentCantBeDoneWithOpenWork:
    @pytest.mark.django_db
    def test_marking_a_parent_done_is_refused_while_a_sub_item_is_open(self, session_client, project, states, tree):
        refused = session_client.patch(
            issue_url(project, tree["parent"].id), {"state_id": str(states["Done"].id)}, format="json"
        )
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert label(tree["open"]) in refused.data["error"] and "still open" in refused.data["error"]
        tree["parent"].refresh_from_db()
        assert tree["parent"].state_id == states["In Progress"].id

        # once the open one is cancelled (cancelled counts as finished) it goes through
        Issue.objects.filter(pk=tree["open"].pk).update(state=states["Cancelled"])
        allowed = session_client.patch(
            issue_url(project, tree["parent"].id), {"state_id": str(states["Done"].id)}, format="json"
        )
        assert allowed.status_code == status.HTTP_204_NO_CONTENT
        tree["parent"].refresh_from_db()
        assert tree["parent"].state_id == states["Done"].id

    @pytest.mark.django_db
    def test_work_further_down_counts_too(self, session_client, project, states, tree):
        Issue.objects.filter(pk=tree["open"].pk).update(state=states["Done"])
        grandchild = make(project, states["On QA"], "Atomic Reservation Mechanics", tree["open"])
        refused = session_client.patch(
            issue_url(project, tree["parent"].id), {"state_id": str(states["Done"].id)}, format="json"
        )
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert label(grandchild) in refused.data["error"]

    @pytest.mark.django_db
    def test_sub_items_stay_free_to_change_under_a_done_parent(self, session_client, project, states, tree):
        """Reopening one, or adding an open one, is allowed; the parent stays Done and the list shows the progress."""
        Issue.objects.filter(pk=tree["open"].pk).update(state=states["Done"])
        done = session_client.patch(
            issue_url(project, tree["parent"].id), {"state_id": str(states["Done"].id)}, format="json"
        )
        assert done.status_code == status.HTTP_204_NO_CONTENT

        reopened = session_client.patch(
            issue_url(project, tree["done"].id), {"state_id": str(states["In Progress"].id)}, format="json"
        )
        assert reopened.status_code == status.HTTP_204_NO_CONTENT

        parent_id = str(tree["parent"].id)
        created = session_client.post(issue_url(project), {"name": "Late task", "parent_id": parent_id}, format="json")
        assert created.status_code == status.HTTP_201_CREATED
        loose = make(project, states["Todo"], "Loose task")
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{parent_id}/sub-issues/"
        assert session_client.post(url, {"sub_issue_ids": [str(loose.id)]}, format="json").status_code == 200

        tree["parent"].refresh_from_db()
        assert tree["parent"].state_id == states["Done"].id
        rows = session_client.get(issue_url(project)).data["results"]
        parent = next(row for row in rows if str(row["id"]) == parent_id)
        assert (parent["sub_issues_done_count"], parent["sub_issues_open_count"]) == (1, 3)

    @pytest.mark.django_db
    def test_the_public_api_follows_the_same_rule(self, api_key_client, project, states, tree):
        url = f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{tree['parent'].id}/"
        refused = api_key_client.patch(url, {"state": str(states["Done"].id)}, format="json")
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert label(tree["open"]) in refused.data["error"]


@pytest.mark.contract
class TestParentFollowsItsSubItems:
    @pytest.mark.django_db
    def test_finishing_the_last_open_sub_item_marks_the_parent_done(self, session_client, project, states, tree):
        with mock.patch("plane.bgtasks.issue_activities_task.issue_activity.delay") as activity:
            finished = session_client.patch(
                issue_url(project, tree["open"].id), {"state_id": str(states["Done"].id)}, format="json"
            )
        assert finished.status_code == status.HTTP_204_NO_CONTENT
        tree["parent"].refresh_from_db()
        assert tree["parent"].state_id == states["Done"].id and tree["parent"].completed_at is not None
        # recorded in the parent's activity like any state change
        parent_calls = [call for call in activity.call_args_list if call.kwargs["issue_id"] == str(tree["parent"].id)]
        assert len(parent_calls) == 1
        assert json.loads(parent_calls[0].kwargs["requested_data"]) == {"state_id": str(states["Done"].id)}

    @pytest.mark.django_db
    def test_not_while_work_is_open_or_when_everything_was_cancelled(self, session_client, project, states, tree):
        other = make(project, states["Todo"], "Offer Timeout & Auto-Offline Handlers", tree["parent"])
        session_client.patch(issue_url(project, tree["open"].id), {"state_id": str(states["Done"].id)}, format="json")
        tree["parent"].refresh_from_db()
        assert tree["parent"].state_id == states["In Progress"].id  # one still open

        # a parent whose sub-work items were all cancelled isn't called done
        lone = make(project, states["In Progress"], "Dropped idea")
        only = make(project, states["Todo"], "Spike", lone)
        session_client.patch(issue_url(project, only.id), {"state_id": str(states["Cancelled"].id)}, format="json")
        lone.refresh_from_db()
        assert lone.state_id == states["In Progress"].id

        # finishing the last one does it, cancelled or not
        session_client.patch(issue_url(project, other.id), {"state_id": str(states["Cancelled"].id)}, format="json")
        tree["parent"].refresh_from_db()
        assert tree["parent"].state_id == states["Done"].id

    @pytest.mark.django_db
    def test_it_goes_up_the_tree_and_through_the_public_api(self, api_key_client, project, states, tree):
        top = make(project, states["In Progress"], "Dispatch")
        Issue.objects.filter(pk=tree["parent"].pk).update(parent=top)
        url = f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{tree['open'].id}/"
        assert api_key_client.patch(url, {"state": str(states["Done"].id)}, format="json").status_code == 200
        tree["parent"].refresh_from_db()
        top.refresh_from_db()
        assert tree["parent"].state_id == states["Done"].id and top.state_id == states["Done"].id


@pytest.mark.contract
class TestSubItemProgressOnLists:
    @pytest.mark.django_db
    def test_rows_carry_done_and_open_counts(self, session_client, project, states, tree):
        make(project, states["Cancelled"], "Old SMS provider cleanup", tree["parent"])
        response = session_client.get(issue_url(project))
        assert response.status_code == status.HTTP_200_OK
        rows = response.data.get("results", response.data)
        if isinstance(rows, dict):  # grouped: {group: {"results": [...]}}
            rows = [row for group in rows.values() for row in group.get("results", [])]
        parent = next(row for row in rows if str(row["id"]) == str(tree["parent"].id))
        # the cancelled one counts as neither done nor open
        assert parent["sub_issues_count"] == 3
        assert (parent["sub_issues_done_count"], parent["sub_issues_open_count"]) == (1, 1)
        leaf = next(row for row in rows if str(row["id"]) == str(tree["done"].id))
        assert (leaf["sub_issues_done_count"], leaf["sub_issues_open_count"]) == (0, 0)
