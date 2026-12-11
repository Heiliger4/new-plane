"""Contract tests for the workflow: steps, team labels, steps starting each other, and sending work back."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    IssueRelation,
    Label,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    WorkflowStep,
    WorkflowStepItem,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def quiet_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.time_tracking_signals.enqueue"),
        mock.patch("plane.bgtasks.issue_activities_task.issue_activity.delay"),
    ):
        yield


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}", first_name=prefix)


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Workflow", identifier="WFL", workspace=workspace, created_by=create_user, workflow_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(db, project):
    rows = [
        ("Backlog", "backlog", True),
        ("Todo", "unstarted", False),
        ("In Progress", "started", False),
        ("In Review", "started", False),
        ("Done", "completed", False),
        ("Cancelled", "cancelled", False),
    ]
    return {
        name: State.objects.create(
            name=name, project=project, workspace=project.workspace, group=group, default=default, sequence=index
        )
        for index, (name, group, default) in enumerate(rows)
    }


@pytest.fixture
def people(db, workspace, project):
    result = {}
    for key in ["product", "fe", "be", "qa", "outsider"]:
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
        result[key] = user
    return result


@pytest.fixture
def teams(db, project, people):
    result = {}
    for key, name in [("product", "Product"), ("fe", "Frontend"), ("be", "Backend"), ("qa", "QA")]:
        team = ProjectTeam.objects.create(project=project, name=name, lead=people[key])
        ProjectTeamMember.objects.create(team=team, member=people[key], project=project)
        result[key] = team
    return result


def url(workspace, project, suffix=""):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/{suffix}"


def chain(teams, qa_needs_bug=False):
    return {
        "steps": [
            {"id": "prd", "name": "PRD", "team_ids": [str(teams["product"].id)]},
            {"id": "ui", "name": "UI design", "after": ["prd"], "send_back_to": ["prd"]},
            {"id": "arch", "name": "Architecture", "team_ids": [str(teams["be"].id)], "after": ["prd"]},
            {
                "id": "build",
                "name": "Build",
                "team_ids": [str(teams["fe"].id), str(teams["be"].id)],
                "after": ["ui", "arch"],
            },
            {
                "id": "qa",
                "name": "QA",
                "team_ids": [str(teams["qa"].id)],
                "after": ["build"],
                "send_back_to": ["build"],
                "send_back_needs_bug": qa_needs_bug,
            },
        ],
        "labels": [],
    }


def save_chain(session_client, workspace, project, teams, **kwargs):
    response = session_client.put(url(workspace, project, "workflow/"), chain(teams, **kwargs), format="json")
    assert response.status_code == 200, response.data
    return response.data


def items_by_step(feature):
    result = {}
    for item in WorkflowStepItem.objects.filter(feature=feature).select_related("step", "issue", "team"):
        result.setdefault(item.step.name, []).append(item)
    return result


def move(issue, state):
    issue = Issue.objects.get(pk=issue.pk)
    issue.state = state
    issue.save()
    return issue


def state_name(issue):
    return Issue.objects.select_related("state").get(pk=issue.pk).state.name


@pytest.fixture
def feature(db, project, states):
    return Issue.objects.create(name="Bill payments", project=project, state=states["Backlog"])


@pytest.mark.contract
class TestSettings:
    @pytest.mark.django_db
    def test_save_and_read_the_chain_and_labels(self, session_client, workspace, project, teams, states):
        body = chain(teams)
        body["labels"] = [
            {"team_id": str(teams["qa"].id), "state_id": str(states["In Progress"].id), "label": "Testing"}
        ]
        response = session_client.put(url(workspace, project, "workflow/"), body, format="json")
        assert response.status_code == 200, response.data
        names = [step["name"] for step in response.data["steps"]]
        assert names == ["PRD", "UI design", "Architecture", "Build", "QA"]
        build = response.data["steps"][3]
        assert len(build["after"]) == 2 and len(build["team_ids"]) == 2
        assert response.data["labels"][0]["label"] == "Testing"

        # saving again with the real ids keeps the steps and drops the missing one
        steps = response.data["steps"][:4]
        response = session_client.put(
            url(workspace, project, "workflow/"), {"steps": steps, "labels": []}, format="json"
        )
        assert response.status_code == 200
        assert WorkflowStep.objects.filter(project=project).count() == 4
        assert response.data["labels"] == []

    @pytest.mark.django_db
    def test_refuses_a_circle_and_members(self, session_client, workspace, project, teams, people):
        body = {"steps": [{"id": "a", "name": "A", "after": ["b"]}, {"id": "b", "name": "B", "after": ["a"]}]}
        response = session_client.put(url(workspace, project, "workflow/"), body, format="json")
        assert response.status_code == 400
        response = client_for(people["fe"]).put(url(workspace, project, "workflow/"), chain(teams), format="json")
        assert response.status_code == 403
        assert client_for(people["fe"]).get(url(workspace, project, "workflow/")).status_code == 200


@pytest.mark.contract
class TestSteps:
    @pytest.mark.django_db
    def test_add_steps_and_move_through_them(self, session_client, workspace, project, teams, states, people, feature):
        save_chain(session_client, workspace, project, teams)
        response = session_client.post(url(workspace, project, f"issues/{feature.id}/workflow/steps/"))
        assert response.status_code == 201, response.data
        steps = items_by_step(feature)
        assert {name: len(items) for name, items in steps.items()} == {
            "PRD": 1,
            "UI design": 1,
            "Architecture": 1,
            "Build": 2,
            "QA": 1,
        }
        prd = steps["PRD"][0].issue
        assert state_name(prd) == "Todo"
        assert prd.parent_id == feature.id
        assert IssueAssignee.objects.filter(issue=prd, assignee=people["product"]).exists()
        assert all(state_name(item.issue) == "Backlog" for name in ["UI design", "Build", "QA"] for item in steps[name])
        assert {item.issue.name for item in steps["Build"]} == {
            "Build (Frontend) · Bill payments",
            "Build (Backend) · Bill payments",
        }

        # adding twice is refused
        assert session_client.post(url(workspace, project, f"issues/{feature.id}/workflow/steps/")).status_code == 400

        move(prd, states["In Progress"])
        assert state_name(feature) == "In Progress"
        move(prd, states["Done"])
        assert state_name(steps["UI design"][0].issue) == "Todo"
        assert state_name(steps["Architecture"][0].issue) == "Todo"
        assert state_name(steps["Build"][0].issue) == "Backlog"

        move(steps["UI design"][0].issue, states["Done"])
        assert state_name(steps["Build"][0].issue) == "Backlog"
        move(steps["Architecture"][0].issue, states["Done"])
        assert all(state_name(item.issue) == "Todo" for item in steps["Build"])

        for item in steps["Build"]:
            move(item.issue, states["Done"])
        assert state_name(steps["QA"][0].issue) == "Todo"
        move(steps["QA"][0].issue, states["Done"])
        assert state_name(feature) == "Done"

        data = session_client.get(url(workspace, project, f"issues/{steps['QA'][0].issue_id}/workflow/")).data
        assert data["feature"]["id"] == str(feature.id)
        assert data["current_issue_id"] == str(steps["QA"][0].issue_id)
        assert [step["status"] for step in data["steps"]] == ["done"] * 5

    @pytest.mark.django_db
    def test_nothing_inside_a_step_gets_steps(self, session_client, workspace, project, teams, states, feature):
        save_chain(session_client, workspace, project, teams)
        assert session_client.post(url(workspace, project, f"issues/{feature.id}/workflow/steps/")).status_code == 201
        step_item = items_by_step(feature)["PRD"][0].issue
        child = Issue.objects.create(name="Draft", project=project, state=states["Backlog"], parent=step_item)
        grandchild = Issue.objects.create(name="Review", project=project, state=states["Backlog"], parent=child)
        for issue in (step_item, child, grandchild):
            data = session_client.get(url(workspace, project, f"issues/{issue.id}/workflow/")).data
            assert data["can_add_steps"] is False
            refused = session_client.post(url(workspace, project, f"issues/{issue.id}/workflow/steps/"))
            assert refused.status_code == 400 and "part of a step" in refused.data["error"]
        assert not WorkflowStepItem.objects.filter(feature__in=[child, grandchild]).exists()
        # a work item outside any step still can
        other = Issue.objects.create(name="Cards", project=project, state=states["Backlog"])
        assert session_client.get(url(workspace, project, f"issues/{other.id}/workflow/")).data["can_add_steps"]

    @pytest.mark.django_db
    def test_labels_show_on_the_feature(self, session_client, workspace, project, teams, states, feature):
        body = chain(teams)
        body["labels"] = [
            {"team_id": str(teams["product"].id), "state_id": str(states["Todo"].id), "label": "PRD to write"}
        ]
        assert session_client.put(url(workspace, project, "workflow/"), body, format="json").status_code == 200
        data = session_client.post(url(workspace, project, f"issues/{feature.id}/workflow/steps/")).data
        assert data["steps"][0]["items"][0]["label"] == "PRD to write"
        assert data["steps"][1]["items"][0]["label"] == "Backlog"

    @pytest.mark.django_db
    def test_nothing_happens_when_turned_off(self, session_client, workspace, project, teams, states, feature):
        save_chain(session_client, workspace, project, teams)
        session_client.post(url(workspace, project, f"issues/{feature.id}/workflow/steps/"))
        Project.objects.filter(pk=project.pk).update(workflow_view=False)
        prd = items_by_step(feature)["PRD"][0].issue
        move(prd, states["Done"])
        assert state_name(items_by_step(feature)["UI design"][0].issue) == "Backlog"
        other = Issue.objects.create(name="Other", project=project, state=states["Backlog"])
        assert session_client.post(url(workspace, project, f"issues/{other.id}/workflow/steps/")).status_code == 403

    @pytest.mark.django_db
    def test_steps_group_states_and_filter_work_items(self, session_client, workspace, project, teams, states):
        import json

        body = chain(teams)
        by_id = {row["id"]: row for row in body["steps"]}
        by_id["prd"]["state_ids"] = [str(states["Todo"].id), str(states["In Review"].id)]
        by_id["build"]["state_ids"] = [str(states["In Progress"].id)]
        saved = session_client.put(url(workspace, project, "workflow/"), body, format="json")
        assert saved.status_code == 200, saved.data
        steps = {row["name"]: row for row in saved.data["steps"]}
        assert set(steps["PRD"]["state_ids"]) == {str(states["Todo"].id), str(states["In Review"].id)}
        assert steps["QA"]["state_ids"] == []

        def make(name, state):
            return Issue.objects.create(name=name, project=project, workspace=project.workspace, state=states[state])

        make("Write the PRD", "Todo")
        make("Review the PRD", "In Review")
        make("Build it", "In Progress")
        make("Shared backlog", "Backlog")

        def names(filters):
            response = session_client.get(url(workspace, project, "issues/"), {"filters": json.dumps(filters)})
            assert response.status_code == 200, response.data
            return {item["name"] for item in response.data["results"]}

        assert names({"workflow_step_id": steps["PRD"]["id"]}) == {"Write the PRD", "Review the PRD"}
        both = f"{steps['PRD']['id']},{steps['Build']['id']}"
        assert names({"workflow_step_id__in": both}) == {"Write the PRD", "Review the PRD", "Build it"}

        # a state belongs to one step only (the page sends back the saved steps)
        body = {"steps": saved.data["steps"], "labels": []}
        build = next(row for row in body["steps"] if row["name"] == "Build")
        build["state_ids"] = [str(states["Todo"].id)]
        refused = session_client.put(url(workspace, project, "workflow/"), body, format="json")
        assert refused.status_code == 400 and "one step" in str(refused.data)
        # an older page that doesn't send the states leaves them as they are
        for row in body["steps"]:
            row.pop("state_ids", None)
        kept = session_client.put(url(workspace, project, "workflow/"), body, format="json")
        assert {row["name"]: len(row["state_ids"]) for row in kept.data["steps"]}["PRD"] == 2


def run_to_qa(session_client, workspace, project, teams, states, feature, **kwargs):
    save_chain(session_client, workspace, project, teams, **kwargs)
    session_client.post(url(workspace, project, f"issues/{feature.id}/workflow/steps/"))
    steps = items_by_step(feature)
    for name in ["PRD", "UI design", "Architecture", "Build"]:
        for item in steps[name]:
            move(item.issue, states["Done"])
    move(steps["QA"][0].issue, states["In Progress"])
    return steps


@pytest.mark.contract
class TestSendBack:
    @pytest.mark.django_db
    def test_qa_sends_frontend_back(self, session_client, workspace, project, teams, states, people, feature):
        steps = run_to_qa(session_client, workspace, project, teams, states, feature)
        qa = steps["QA"][0]
        frontend = next(item for item in steps["Build"] if item.team_id == teams["fe"].id)
        backend = next(item for item in steps["Build"] if item.team_id == teams["be"].id)
        bug_label = Label.objects.create(project=project, workspace=workspace, name="Bug")

        response = client_for(people["qa"]).post(
            url(workspace, project, f"issues/{qa.issue_id}/workflow/send-back/"),
            {
                "to": [str(frontend.issue_id)],
                "reason": "Receipt shows the wrong amount",
                "bug_name": "Receipt rounding",
            },
            format="json",
        )
        assert response.status_code == 200, response.data
        assert state_name(frontend.issue) == "In Progress"
        assert state_name(backend.issue) == "Done"
        assert state_name(qa.issue) == "Backlog"
        assert WorkflowStepItem.objects.get(pk=frontend.pk).rework_count == 1
        comment = IssueComment.objects.get(issue=frontend.issue)
        assert "Receipt shows the wrong amount" in comment.comment_html
        bug = Issue.objects.get(name="Receipt rounding")
        assert bug.parent_id == feature.id
        assert IssueLabel.objects.filter(issue=bug, label=bug_label).exists()
        assert IssueAssignee.objects.filter(issue=bug, assignee=people["fe"]).exists()
        assert IssueRelation.objects.filter(issue=bug, related_issue=frontend.issue).exists()
        assert state_name(feature) == "In Progress"

        build = next(step for step in response.data["steps"] if step["name"] == "Build")
        assert {item["rework_count"] for item in build["items"]} == {0, 1}

        # fixed: Build is done again, so QA is back in Todo
        move(frontend.issue, states["Done"])
        assert state_name(qa.issue) == "Todo"

    @pytest.mark.django_db
    def test_rules(self, session_client, workspace, project, teams, states, people, feature):
        steps = run_to_qa(session_client, workspace, project, teams, states, feature, qa_needs_bug=True)
        qa = steps["QA"][0]
        frontend = steps["Build"][0]
        send = url(workspace, project, f"issues/{qa.issue_id}/workflow/send-back/")
        qa_client = client_for(people["qa"])

        assert qa_client.post(send, {"to": [str(frontend.issue_id)], "reason": "x"}, format="json").status_code == 400
        assert (
            qa_client.post(send, {"to": [str(frontend.issue_id)], "bug_name": "Bug"}, format="json").status_code == 400
        )
        prd = steps["PRD"][0]
        response = qa_client.post(send, {"to": [str(prd.issue_id)], "reason": "x", "bug_name": "Bug"}, format="json")
        assert response.status_code == 400
        response = client_for(people["outsider"]).post(
            send, {"to": [str(frontend.issue_id)], "reason": "x", "bug_name": "Bug"}, format="json"
        )
        assert response.status_code == 403
        not_a_step = url(workspace, project, f"issues/{feature.id}/workflow/send-back/")
        assert session_client.post(not_a_step, {"to": [], "reason": "x"}, format="json").status_code == 400
        assert state_name(qa.issue) == "In Progress"


@pytest.mark.contract
class TestBoard:
    @pytest.mark.django_db
    def test_features_by_step(self, session_client, workspace, project, teams, states, feature):
        save_chain(session_client, workspace, project, teams)
        session_client.post(url(workspace, project, f"issues/{feature.id}/workflow/steps/"))
        move(items_by_step(feature)["PRD"][0].issue, states["Done"])
        data = session_client.get(url(workspace, project, "workflow/board/")).data
        assert [step["name"] for step in data["steps"]] == ["PRD", "UI design", "Architecture", "Build", "QA"]
        (row,) = data["features"]
        assert row["id"] == str(feature.id)
        assert [cell["status"] for cell in row["cells"]] == ["done", "now", "now", "next", "next"]
        assert row["current_steps"] == ["UI design", "Architecture"]
        assert row["done"] == 1 and row["total"] == 5
        assert row["cells"][3]["waits_for"] == ["UI design", "Architecture"]
        assert len(row["cells"][3]["items"]) == 2

    @pytest.mark.django_db
    def test_guests_never_see_it(self, workspace, project, feature):
        from plane.db.models import User, WorkspaceMember

        guest = User.objects.create(email=f"{uuid4().hex}@example.com", username=uuid4().hex)
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
        client = client_for(guest)
        for path in ("workflow/board/", "workflow/", f"issues/{feature.id}/workflow/"):
            assert client.get(url(workspace, project, path)).status_code == 403, path
