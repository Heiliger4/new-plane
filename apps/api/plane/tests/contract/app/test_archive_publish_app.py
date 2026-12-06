"""Archiving and publishing a project are for its admins; a published board stays tied to its own project."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    DeployBoard,
    Intake,
    Issue,
    IssueVote,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


def person(workspace, project, role):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"ap-{uid}@eaglelionsystems.com", username=f"ap_{uid}", first_name="A")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Pub", identifier="PUB", workspace=workspace, created_by=create_user)
    other = Project.objects.create(name="Other", identifier="OTR", workspace=workspace, created_by=create_user)
    for p in (project, other):
        ProjectMember.objects.create(project=p, member=create_user, role=20, is_active=True)
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    return {
        "workspace": workspace,
        "project": project,
        "other": other,
        "admin": admin,
        "member": person(workspace, project, 15),
        "guest": person(workspace, project, 5),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


@pytest.mark.contract
class TestArchiving:
    @pytest.mark.django_db
    def test_only_admins_archive_and_restore(self, setup):
        url = f"{setup['base']}/archive/"
        for who in ("member", "guest"):
            assert setup[who].post(url).status_code == 403
        assert Project.objects.get(pk=setup["project"].pk).archived_at is None
        assert setup["admin"].post(url).status_code == 200
        assert Project.objects.get(pk=setup["project"].pk).archived_at is not None
        assert setup["member"].delete(url).status_code == 403
        assert setup["admin"].delete(url).status_code == 204
        assert Project.objects.get(pk=setup["project"].pk).archived_at is None


@pytest.mark.contract
class TestPublishing:
    @pytest.mark.django_db
    def test_only_admins_publish_change_and_unpublish(self, setup):
        url = f"{setup['base']}/project-deploy-boards/"
        for who in ("member", "guest"):
            assert setup[who].post(url, {"is_comments_enabled": True}, format="json").status_code == 403
        assert not DeployBoard.objects.filter(project=setup["project"]).exists()

        published = setup["admin"].post(url, {"is_comments_enabled": True}, format="json")
        assert published.status_code == 200, published.data
        board_id = published.data["id"]
        # everyone in the project sees that it is published
        assert setup["member"].get(url).data["id"] == board_id

        assert setup["member"].patch(f"{url}{board_id}/", {"is_votes_enabled": True}, format="json").status_code == 403
        assert setup["member"].delete(f"{url}{board_id}/").status_code == 403
        changed = setup["admin"].patch(f"{url}{board_id}/", {"is_votes_enabled": True}, format="json")
        assert changed.status_code == 200 and changed.data["is_votes_enabled"] is True
        assert setup["admin"].delete(f"{url}{board_id}/").status_code == 204
        assert not DeployBoard.objects.filter(pk=board_id).exists()

    @pytest.mark.django_db
    def test_another_projects_board_cannot_be_reached_or_moved(self, setup):
        foreign = DeployBoard.objects.create(
            entity_name="project", entity_identifier=setup["other"].id, project=setup["other"]
        )
        url = f"{setup['base']}/project-deploy-boards/{foreign.id}/"
        assert setup["admin"].patch(url, {"is_votes_enabled": True}, format="json").status_code == 404
        assert setup["admin"].delete(url).status_code == 404
        assert DeployBoard.objects.filter(pk=foreign.pk).exists()

        mine = setup["admin"].post(f"{setup['base']}/project-deploy-boards/", {}, format="json").data
        moved = setup["admin"].patch(
            f"{setup['base']}/project-deploy-boards/{mine['id']}/",
            {"entity_identifier": str(setup["other"].id)},
            format="json",
        )
        assert moved.status_code == 200
        assert str(DeployBoard.objects.get(pk=mine["id"]).entity_identifier) == str(setup["project"].id)

    @pytest.mark.django_db
    def test_the_published_intake_must_be_this_projects(self, setup):
        foreign_intake = Intake.objects.create(name="Theirs", project=setup["other"])
        own_intake = Intake.objects.create(name="Ours", project=setup["project"])
        url = f"{setup['base']}/project-deploy-boards/"
        assert setup["admin"].post(url, {"intake": str(foreign_intake.id)}, format="json").status_code == 400
        board = setup["admin"].post(url, {"intake": str(own_intake.id)}, format="json")
        assert board.status_code == 200
        bad = setup["admin"].patch(f"{url}{board.data['id']}/", {"intake": str(foreign_intake.id)}, format="json")
        assert bad.status_code == 400


@pytest.mark.contract
class TestPublicIntake:
    @pytest.mark.django_db
    def test_requests_only_go_to_the_published_intake(self, setup, create_user):
        own_intake = Intake.objects.create(name="Ours", project=setup["project"])
        foreign_intake = Intake.objects.create(name="Theirs", project=setup["other"])
        board = DeployBoard.objects.create(
            entity_name="project", entity_identifier=setup["project"].id, project=setup["project"], intake=own_intake
        )
        client = APIClient()
        client.force_authenticate(user=create_user)
        body = {"issue": {"name": "Please add dark mode"}}
        wrong = client.post(
            f"/api/public/anchor/{board.anchor}/intakes/{foreign_intake.id}/intake-issues/", body, format="json"
        )
        assert wrong.status_code == 400
        right = client.post(
            f"/api/public/anchor/{board.anchor}/intakes/{own_intake.id}/intake-issues/", body, format="json"
        )
        assert right.status_code == 200, right.data


@pytest.mark.contract
class TestPublicBoardVotes:
    @pytest.mark.django_db
    def test_issues_nobody_voted_on_come_with_empty_lists(self, setup, create_user):
        """The space app adds a vote to the issue's list of votes: null there made every first vote fail."""
        project = setup["project"]
        board = DeployBoard.objects.create(
            entity_name="project", entity_identifier=project.id, project=project, is_votes_enabled=True
        )
        todo = State.objects.create(name="Todo", group="unstarted", project=project, default=True)
        quiet = Issue.objects.create(name="Nobody voted", project=project, state=todo)
        voted = Issue.objects.create(name="Someone voted", project=project, state=todo)
        IssueVote.objects.create(issue=voted, actor=create_user, vote=1, project=project, workspace=project.workspace)
        ProjectMember.objects.get_or_create(project=project, member=create_user, defaults={"role": 20})
        visitor = APIClient()
        visitor.force_authenticate(user=create_user)

        listed = visitor.get(f"/api/public/anchor/{board.anchor}/issues/")
        assert listed.status_code == 200, listed.data
        found = {}

        def walk(value):
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict) and "vote_items" in item:
                        found[str(item["id"])] = item
                    else:
                        walk(item)
            elif isinstance(value, dict):
                for item in value.values():
                    walk(item)

        walk(listed.json())
        assert found[str(quiet.id)]["vote_items"] == [] and found[str(quiet.id)]["reaction_items"] == []
        assert [vote["vote"] for vote in found[str(voted.id)]["vote_items"]] == [1]

        one = visitor.get(f"/api/public/anchor/{board.anchor}/issues/{quiet.id}/")
        assert one.status_code == 200, one.data
        assert one.json()["vote_items"] == [] and one.json()["reaction_items"] == []


@pytest.mark.contract
class TestPublicBoardComments:
    @pytest.mark.django_db
    def test_a_comment_notifies_the_people_it_mentions(self, setup, create_user):
        """A comment on a published board goes through the same notifications as one in the app (mentions), without
        subscribing the visitor to the work item."""
        project = setup["project"]
        board = DeployBoard.objects.create(
            entity_name="project", entity_identifier=project.id, project=project, is_comments_enabled=True
        )
        todo = State.objects.create(name="Todo", group="unstarted", project=project, default=True)
        issue = Issue.objects.create(name="Commented", project=project, state=todo)
        ProjectMember.objects.get_or_create(project=project, member=create_user, defaults={"role": 20})
        visitor = APIClient()
        visitor.force_authenticate(user=create_user)
        visitor.force_authenticate(user=create_user)
        mention = f'<mention-component entity_name="user_mention" entity_identifier="{create_user.id}">'
        body = {"comment_html": f"<p>{mention}</mention-component></p>"}
        with mock.patch("plane.space.views.issue.issue_activity.delay") as activity:
            created = visitor.post(
                f"/api/public/anchor/{board.anchor}/issues/{issue.id}/comments/", body, format="json"
            )
        assert created.status_code == 201, created.data
        kwargs = activity.call_args.kwargs
        assert kwargs["type"] == "comment.activity.created"
        assert kwargs["notification"] is True and kwargs["subscriber"] is False
