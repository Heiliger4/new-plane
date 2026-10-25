"""
Routes that reuse the framework's generic list/read/update/delete/create: someone outside the workspace, or a
workspace member outside the project, gets nothing from them and changes nothing.
"""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    CommentReaction,
    Cycle,
    CycleIssue,
    Intake,
    Issue,
    IssueComment,
    IssueReaction,
    IssueView,
    Module,
    ModuleIssue,
    Notification,
    Project,
    ProjectMember,
    State,
    Sticky,
    User,
    Workspace,
    WorkspaceMember,
)

REFUSED = (401, 403, 404, 405)


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def world(db, workspace, create_user):
    owner = create_user
    project = Project.objects.create(name="Secret", identifier="SEC", workspace=workspace, created_by=owner)
    ProjectMember.objects.create(project=project, member=owner, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    issue = Issue.objects.create(name="Private plan", project=project, state=state)
    comment = IssueComment.objects.create(issue=issue, project=project, comment_html="<p>secret</p>", actor=owner)
    cycle = Cycle.objects.create(name="Sprint", project=project, owned_by=owner)
    module = Module.objects.create(name="Mod", project=project)
    CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)
    ModuleIssue.objects.create(module=module, issue=issue, project=project)
    IssueReaction.objects.create(issue=issue, project=project, actor=owner, reaction="1f44d")
    CommentReaction.objects.create(comment=comment, project=project, actor=owner, reaction="1f44d")
    intake = Intake.objects.create(name="Intake", project=project, is_default=True)
    view = IssueView.objects.create(name="Mine", project=project, workspace=workspace, query={}, owned_by=owner)
    ws_view = IssueView.objects.create(name="Workspace view", workspace=workspace, query={}, owned_by=owner)
    sticky = Sticky.objects.create(name="note", workspace=workspace, owner=owner)
    notification = Notification.objects.create(
        workspace=workspace, project=project, entity_name="issue", sender="x", receiver=owner, title="secret"
    )

    stranger = make_user("stranger")  # in another workspace entirely
    other_ws = Workspace.objects.create(name="Elsewhere", owner=stranger, slug=f"elsewhere-{uuid4().hex[:6]}")
    WorkspaceMember.objects.create(workspace=other_ws, member=stranger, role=20)
    colleague = make_user("colleague")  # in the workspace, not in the project
    WorkspaceMember.objects.create(workspace=workspace, member=colleague, role=15)

    s, p = workspace.slug, project.id
    return {
        "ids": locals(),
        "stranger": client_for(stranger),
        "colleague": client_for(colleague),
        "project_routes": [
            ("put", f"/api/workspaces/{s}/projects/{p}/cycles/{cycle.id}/", {"name": "x"}),
            ("get", f"/api/workspaces/{s}/projects/{p}/cycles/{cycle.id}/cycle-issues/{issue.id}/", None),
            ("patch", f"/api/workspaces/{s}/projects/{p}/cycles/{cycle.id}/cycle-issues/{issue.id}/", {}),
            ("get", f"/api/workspaces/{s}/projects/{p}/user-favorite-cycles/", None),
            ("post", f"/api/workspaces/{s}/projects/{p}/intakes/", {"name": "Spam"}),
            ("get", f"/api/workspaces/{s}/projects/{p}/intakes/{intake.id}/", None),
            ("patch", f"/api/workspaces/{s}/projects/{p}/intakes/{intake.id}/", {"name": "x"}),
            ("put", f"/api/workspaces/{s}/projects/{p}/issues/{issue.id}/", {"name": "x"}),
            ("get", f"/api/workspaces/{s}/projects/{p}/issues/{issue.id}/comments/", None),
            ("get", f"/api/workspaces/{s}/projects/{p}/issues/{issue.id}/comments/{comment.id}/", None),
            (
                "put",
                f"/api/workspaces/{s}/projects/{p}/issues/{issue.id}/comments/{comment.id}/",
                {"comment_html": "x"},
            ),
            ("get", f"/api/workspaces/{s}/projects/{p}/issues/{issue.id}/reactions/", None),
            ("get", f"/api/workspaces/{s}/projects/{p}/comments/{comment.id}/reactions/", None),
            ("put", f"/api/workspaces/{s}/projects/{p}/modules/{module.id}/", {"name": "x"}),
            ("get", f"/api/workspaces/{s}/projects/{p}/modules/{module.id}/issues/{issue.id}/", None),
            ("patch", f"/api/workspaces/{s}/projects/{p}/modules/{module.id}/issues/{issue.id}/", {}),
            ("put", f"/api/workspaces/{s}/projects/{p}/", {"name": "x"}),
            ("get", f"/api/workspaces/{s}/projects/{p}/states/{state.id}/", None),
            ("post", f"/api/workspaces/{s}/projects/{p}/views/", {"name": "Spy", "query": {}}),
            ("put", f"/api/workspaces/{s}/projects/{p}/views/{view.id}/", {"name": "x", "query": {}}),
            ("get", f"/api/workspaces/{s}/projects/{p}/user-favorite-views/", None),
        ],
        "workspace_routes": [
            ("post", f"/api/workspaces/{s}/views/", {"name": "Spy", "query": {}}),
            ("put", f"/api/workspaces/{s}/views/{ws_view.id}/", {"name": "x", "query": {}}),
            ("get", f"/api/workspaces/{s}/user-favorite-projects/", None),
        ],
        "personal_routes": [
            ("get", f"/api/workspaces/{s}/users/notifications/{notification.id}/", None),
            ("delete", f"/api/workspaces/{s}/users/notifications/{notification.id}/", None),
            ("get", f"/api/workspaces/{s}/stickies/{sticky.id}/", None),
        ],
    }


def call(client, method, url, body):
    return getattr(client, method)(url, body, format="json") if body is not None else getattr(client, method)(url)


def leaks(response):
    """A refusal, or an empty list: anything else hands over or changes data."""
    if response.status_code in REFUSED:
        return False
    data = getattr(response, "data", None)
    if response.status_code == 200 and data in ([], {"results": []}):
        return False
    if response.status_code == 200 and isinstance(data, dict) and data.get("results") == []:
        return False
    return True


def snapshot(ids):
    return (
        Issue.objects.get(pk=ids["issue"].pk).name,
        IssueComment.objects.get(pk=ids["comment"].pk).comment_html,
        Cycle.objects.get(pk=ids["cycle"].pk).name,
        Module.objects.get(pk=ids["module"].pk).name,
        Project.objects.get(pk=ids["project"].pk).name,
        IssueView.objects.filter(name="Spy").count(),
        Intake.objects.filter(name="Spam").count(),
        Intake.objects.get(pk=ids["intake"].pk).name,
        IssueView.objects.get(pk=ids["view"].pk).name,
        IssueView.objects.get(pk=ids["ws_view"].pk).name,
        Notification.objects.filter(pk=ids["notification"].pk).exists(),
    )


@pytest.mark.contract
class TestOutsiders:
    @pytest.mark.django_db
    def test_someone_from_another_workspace_gets_nothing(self, world):
        before = snapshot(world["ids"])
        routes = world["project_routes"] + world["workspace_routes"] + world["personal_routes"]
        leaked = [
            (method, url, response.status_code)
            for method, url, body in routes
            if leaks(response := call(world["stranger"], method, url, body))
        ]
        assert leaked == []
        assert snapshot(world["ids"]) == before

    @pytest.mark.django_db
    def test_a_colleague_outside_the_project_gets_nothing_from_it(self, world):
        before = snapshot(world["ids"])
        leaked = [
            (method, url, response.status_code)
            for method, url, body in world["project_routes"] + world["personal_routes"]
            if leaks(response := call(world["colleague"], method, url, body))
        ]
        assert leaked == []
        assert snapshot(world["ids"]) == before
