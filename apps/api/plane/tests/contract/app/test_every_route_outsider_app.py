"""
Every workspace route, called by someone signed in to a different workspace: refused (or an empty answer), and
nothing in the victim workspace changes. New routes are covered automatically.
"""

import re
import uuid

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    DeployBoard,
    Intake,
    Issue,
    IssueAssignee,
    IssueComment,
    IssueView,
    Label,
    Module,
    Page,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)

REFUSED = {401, 403, 404, 405}


def routes():
    def walk(patterns, prefix=""):
        for p in patterns:
            if isinstance(p, URLResolver):
                yield from walk(p.url_patterns, prefix + str(p.pattern))
            elif isinstance(p, URLPattern):
                yield prefix + str(p.pattern), p.callback

    for route, callback in walk(get_resolver().url_patterns):
        if "<str:slug>" not in route or "format" in route or not route.startswith("api/"):
            continue
        actions = getattr(callback, "actions", None)
        cls = getattr(callback, "cls", None)
        if cls is None:
            continue
        methods = (
            list(actions) if actions else [m for m in ("get", "post", "patch", "put", "delete") if hasattr(cls, m)]
        )
        yield route, methods


PARAM = re.compile(r"<(?:(\w+):)?(\w+)>")
BY_NAME = {
    "project_id": "project",
    "issue_id": "issue",
    "work_item_id": "issue",
    "cycle_id": "cycle",
    "module_id": "module",
    "comment_id": "comment",
    "page_id": "page",
    "view_id": "view",
    "label_id": "label",
    "state_id": "state",
    "intake_id": "intake",
    "user_id": "owner",
    "member_id": "owner",
}
BY_SEGMENT = {
    "projects": "project",
    "issues": "issue",
    "work-items": "issue",
    "cycles": "cycle",
    "modules": "module",
    "comments": "comment",
    "pages": "page",
    "views": "view",
    "issue-labels": "label",
    "labels": "label",
    "states": "state",
    "intakes": "intake",
    "inboxes": "intake",
    "intake-issues": "issue",
    "inbox-issues": "issue",
}


def fill(route, objects):
    def value(match):
        kind, name = match.group(1), match.group(2)
        if name == "slug":
            return objects["workspace"].slug
        target = BY_NAME.get(name)
        if target is None and name == "pk":
            segment = route[: match.start()].rstrip("/").rsplit("/", 1)[-1]
            target = BY_SEGMENT.get(segment)
        if target is not None:
            return str(objects[target].pk)
        if name in ("project_identifier",):
            return objects["project"].identifier
        if name in ("issue_identifier", "sequence_id"):
            return str(objects["issue"].sequence_id)
        return str(uuid.uuid4()) if kind == "uuid" else "x"

    return "/" + PARAM.sub(value, route)


@pytest.fixture
def victim(db, workspace, create_user):
    owner = create_user
    project = Project.objects.create(name="Zephyr project", identifier="ZEP", workspace=workspace, created_by=owner)
    ProjectMember.objects.create(project=project, member=owner, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    issue = Issue.objects.create(name="Zephyr private plan", project=project, state=state, created_by=owner)
    IssueAssignee.objects.create(issue=issue, assignee=owner, project=project)
    return {
        "workspace": workspace,
        "owner": owner,
        "project": project,
        "state": state,
        "issue": issue,
        "comment": IssueComment.objects.create(
            issue=issue, project=project, comment_html="<p>Zephyr comment</p>", actor=owner
        ),
        "cycle": Cycle.objects.create(name="Zephyr sprint", project=project, owned_by=owner),
        "module": Module.objects.create(name="Zephyr module", project=project),
        "label": Label.objects.create(name="Zephyr label", project=project, workspace=workspace),
        "intake": Intake.objects.create(name="Zephyr intake", project=project, is_default=True),
        "view": IssueView.objects.create(
            name="Zephyr view", project=project, workspace=workspace, query={}, owned_by=owner
        ),
        "page": Page.objects.create(name="Zephyr page", workspace=workspace, owned_by=owner),
    }


def fingerprint(victim):
    ws = victim["workspace"]
    return {
        "workspace": Workspace.objects.filter(pk=ws.pk).values("name", "slug", "owner_id").first(),
        "members": sorted(WorkspaceMember.objects.filter(workspace=ws).values_list("member_id", "role", "is_active")),
        "project_members": sorted(
            ProjectMember.objects.filter(project=victim["project"]).values_list("member_id", "role", "is_active")
        ),
        "projects": sorted(Project.objects.filter(workspace=ws).values_list("id", "name", "archived_at")),
        "issues": sorted(Issue.all_objects.filter(workspace=ws).values_list("id", "name", "state_id", "deleted_at")),
        "comments": sorted(IssueComment.all_objects.filter(workspace=ws).values_list("id", "comment_html")),
        "cycles": sorted(Cycle.all_objects.filter(workspace=ws).values_list("id", "name", "deleted_at")),
        "modules": sorted(Module.all_objects.filter(workspace=ws).values_list("id", "name", "deleted_at")),
        "labels": sorted(Label.all_objects.filter(workspace=ws).values_list("id", "name", "deleted_at")),
        "views": sorted(IssueView.all_objects.filter(workspace=ws).values_list("id", "name", "deleted_at")),
        "pages": sorted(Page.all_objects.filter(workspace=ws).values_list("id", "name", "deleted_at")),
        "intakes": sorted(Intake.all_objects.filter(workspace=ws).values_list("id", "name", "deleted_at")),
        "published": DeployBoard.objects.filter(workspace=ws).count(),
    }


def markers(victim):
    """Anything that would identify the victim's data in a response (the slug is in every URL, so it's left out)."""
    found = {"Zephyr", victim["owner"].email}
    for key, obj in victim.items():
        if key != "workspace":
            found.add(str(obj.pk))
    return found


def leaks(response, secrets):
    body = response.content.decode(errors="ignore") if response.content else ""
    data = getattr(response, "data", None)
    text = body + (str(data) if data is not None else "")
    return [secret for secret in secrets if secret in text]


@pytest.mark.contract
@pytest.mark.django_db
def test_no_route_serves_or_changes_another_workspace(victim, settings):
    stranger = User.objects.create(email="stranger@elsewhere.test", username="stranger_elsewhere", first_name="S")
    home = Workspace.objects.create(name="Elsewhere", owner=stranger, slug="elsewhere-home")
    WorkspaceMember.objects.create(workspace=home, member=stranger, role=20)
    client = APIClient()
    client.force_authenticate(user=stranger)
    client.raise_request_exception = False

    before = fingerprint(victim)
    secrets = markers(victim)
    problems = []
    calls = 0
    for route, methods in routes():
        url = fill(route, victim)
        for method in methods:
            calls += 1
            response = getattr(client, method)(url, {}, format="json")
            leaked = leaks(response, secrets)
            if leaked:
                problems.append(f"{method.upper()} {route} -> {response.status_code} shows {leaked}")
    assert fingerprint(victim) == before
    assert problems == []
    assert calls > 300  # the whole API was exercised

    # control: the same check does catch the data when the owner asks for it
    owner = APIClient()
    owner.force_authenticate(user=victim["owner"])
    detail = owner.get(fill("api/workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:pk>/", victim))
    assert leaks(detail, secrets)


@pytest.mark.contract
@pytest.mark.django_db
def test_no_route_serves_a_project_to_colleagues_outside_it(victim):
    colleague = User.objects.create(email="colleague@same.test", username="colleague_same", first_name="C")
    WorkspaceMember.objects.create(workspace=victim["workspace"], member=colleague, role=15)
    client = APIClient()
    client.force_authenticate(user=colleague)
    client.raise_request_exception = False

    # what's inside the project; the project itself (and the workspace page) may be listed to colleagues
    inside = {key: victim[key] for key in ("issue", "comment", "cycle", "module", "label", "intake", "view")}
    secrets = {str(obj.pk) for obj in inside.values()} | {
        "Zephyr private plan",
        "Zephyr comment",
        "Zephyr sprint",
        "Zephyr module",
        "Zephyr label",
        "Zephyr intake",
        "Zephyr view",
    }
    before = fingerprint(victim)
    problems = []
    for route, methods in routes():
        if "<uuid:project_id>" not in route and "projects/<uuid:pk>" not in route:
            continue
        url = fill(route, victim)
        for method in methods:
            response = getattr(client, method)(url, {}, format="json")
            leaked = leaks(response, secrets)
            if leaked:
                problems.append(f"{method.upper()} {route} -> {response.status_code} shows {leaked}")
            if method != "get" and fingerprint(victim) != before:
                problems.append(f"{method.upper()} {route} -> {response.status_code} changed the project")
                before = fingerprint(victim)
    assert problems == []
