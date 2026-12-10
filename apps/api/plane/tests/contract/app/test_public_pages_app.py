"""
Published projects (space, /api/public/): only logged-in members and invited guests of the project can open them;
nobody else, with or without the link. Nothing of an unpublished project, or of another project, is reachable.
"""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    DeployBoard,
    FileAsset,
    Intake,
    IntakeIssue,
    Issue,
    IssueComment,
    Label,
    Project,
    ProjectMember,
    State,
    User,
)


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    # anonymous public pages are rate limited per address; every test starts with a clean count
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.space.views.issue.issue_activity.delay"),
        mock.patch("plane.space.views.intake.issue_activity.delay"),
        mock.patch("plane.space.views.asset.get_asset_object_metadata.delay"),
    ):
        yield


@pytest.fixture
def published(db, workspace, create_user):
    project = Project.objects.create(name="Public", identifier="PUB", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    issue = Issue.objects.create(name="Visible", project=project, state=state, priority="high")
    Label.objects.create(name="public", project=project, workspace=workspace)
    intake = Intake.objects.create(name="Requests", project=project, workspace=workspace)
    board = DeployBoard.objects.create(
        workspace=workspace,
        project=project,
        entity_identifier=project.id,
        entity_name="project",
        is_comments_enabled=True,
        is_reactions_enabled=True,
        is_votes_enabled=True,
        intake=intake,
    )
    hidden = Project.objects.create(name="Hidden", identifier="HID", workspace=workspace)
    hidden_state = State.objects.create(name="Todo", project=hidden, workspace=workspace, group="unstarted")
    secret = Issue.objects.create(name="Secret", project=hidden, state=hidden_state)
    return {"project": project, "issue": issue, "board": board, "intake": intake, "secret": secret}


def visitor(published=None):
    """A logged-in user; invited to the published project as a guest when `published` is given."""
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"visitor-{uid}@example.com", username=f"visitor_{uid}", first_name="Vi")
    if published:
        ProjectMember.objects.create(project=published["project"], member=user, role=5, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


def reader(published):
    return visitor(published)[1]


def anchor_url(published, path=""):
    return f"/api/public/anchor/{published['board'].anchor}/{path}"


@pytest.mark.contract
class TestReadingAPublishedProject:
    @pytest.mark.django_db
    @pytest.mark.parametrize("path", ["settings/", "meta/", "states/", "labels/", "cycles/", "modules/", "members/"])
    def test_project_details_for_invited_people(self, published, path):
        assert reader(published).get(anchor_url(published, path)).status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_work_items_of_that_project_only(self, published):
        response = reader(published).get(anchor_url(published, "issues/"))
        assert response.status_code == status.HTTP_200_OK
        assert "Secret" not in str(response.data) and "Visible" in str(response.data)

    @pytest.mark.django_db
    @pytest.mark.parametrize("group_by", ["state_id", "priority", "labels__id", "assignees__id"])
    def test_grouped_lists(self, published, group_by):
        response = reader(published).get(anchor_url(published, "issues/"), {"group_by": group_by})
        assert response.status_code == status.HTTP_200_OK, response.data

    @pytest.mark.django_db
    def test_one_work_item(self, published):
        assert reader(published).get(anchor_url(published, f"issues/{published['issue'].id}/")).status_code == 200
        hidden = reader(published).get(anchor_url(published, f"issues/{published['secret'].id}/"))
        assert hidden.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_unknown_or_unpublished_links_show_nothing(self, published):
        assert reader(published).get("/api/public/anchor/not-a-real-anchor/issues/").status_code == 404
        anchor = published["board"].anchor
        published["board"].delete()
        assert reader(published).get(f"/api/public/anchor/{anchor}/issues/").status_code == 404

    @pytest.mark.django_db
    def test_anchor_lookup_and_workspace_boards(self, session_client, workspace, published):
        response = session_client.get(
            f"/api/public/workspaces/{workspace.slug}/projects/{published['project'].id}/anchor/"
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["anchor"] == published["board"].anchor


@pytest.mark.contract
class TestOnlyInvitedPeople:
    @pytest.mark.django_db
    @pytest.mark.parametrize("path", ["settings/", "meta/", "states/", "issues/", "members/"])
    def test_anonymous_and_uninvited_are_refused(self, published, path):
        assert APIClient().get(anchor_url(published, path)).status_code == status.HTTP_401_UNAUTHORIZED
        _, outsider = visitor()
        assert outsider.get(anchor_url(published, path)).status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_inactive_guest_is_refused(self, published):
        user, client = visitor(published)
        ProjectMember.objects.filter(member=user).update(is_active=False)
        assert client.get(anchor_url(published, "issues/")).status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_members_and_guests_get_in(self, published, session_client):
        assert session_client.get(anchor_url(published, "issues/")).status_code == status.HTTP_200_OK
        assert reader(published).get(anchor_url(published, "issues/")).status_code == status.HTTP_200_OK


@pytest.mark.contract
class TestTakingPart:
    @pytest.mark.django_db
    def test_comments_by_signed_in_visitors(self, published):
        user, client = visitor(published)
        url = anchor_url(published, f"issues/{published['issue'].id}/comments/")
        assert APIClient().post(url, {"comment_html": "<p>Hi</p>"}, format="json").status_code == 401
        response = client.post(url, {"comment_html": "<p>Hi</p>"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        comment = response.data["id"]
        assert reader(published).get(url).status_code == status.HTTP_200_OK
        assert client.patch(f"{url}{comment}/", {"comment_html": "<p>Hello</p>"}, format="json").status_code == 200
        # someone else can't change it
        _, other = visitor(published)
        assert other.patch(f"{url}{comment}/", {"comment_html": "<p>x</p>"}, format="json").status_code == 404
        assert client.delete(f"{url}{comment}/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_comment_reactions(self, published):
        user, client = visitor(published)
        comment = IssueComment.objects.create(
            issue=published["issue"], project=published["project"], comment_html="<p>Hi</p>", actor=user
        )
        url = anchor_url(published, f"comments/{comment.id}/reactions/")
        assert client.post(url, {"reaction": "👍"}, format="json").status_code == status.HTTP_201_CREATED
        assert [item["reaction"] for item in client.get(url).data] == ["👍"]
        assert client.delete(f"{url}👍/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_reactions_and_votes(self, published):
        _, client = visitor(published)
        reactions = anchor_url(published, f"issues/{published['issue'].id}/reactions/")
        assert client.post(reactions, {"reaction": "🎉"}, format="json").status_code == status.HTTP_201_CREATED
        assert [item["reaction"] for item in client.get(reactions).data] == ["🎉"]
        assert client.delete(f"{reactions}🎉/").status_code == status.HTTP_204_NO_CONTENT
        votes = anchor_url(published, f"issues/{published['issue'].id}/votes/")
        assert client.post(votes, {"vote": 1}, format="json").status_code == status.HTTP_201_CREATED
        assert [item["vote"] for item in client.get(votes).data] == [1]
        assert client.delete(votes).status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_switched_off_means_refused(self, published):
        DeployBoard.objects.filter(pk=published["board"].pk).update(
            is_comments_enabled=False, is_reactions_enabled=False, is_votes_enabled=False
        )
        _, client = visitor(published)
        issue = published["issue"].id
        assert (
            client.post(
                anchor_url(published, f"issues/{issue}/comments/"), {"comment_html": "x"}, format="json"
            ).status_code
            == 400
        )
        assert (
            client.post(
                anchor_url(published, f"issues/{issue}/reactions/"), {"reaction": "🎉"}, format="json"
            ).status_code
            == 400
        )
        assert (
            client.post(anchor_url(published, f"issues/{issue}/votes/"), {"vote": 1}, format="json").status_code == 400
        )


@pytest.mark.contract
class TestOtherProjectsStayPrivate:
    """A published link only reaches its own project, never another project's work items or comments."""

    @pytest.mark.django_db
    def test_no_comments_reactions_or_votes_on_other_projects(self, published):
        _, client = visitor(published)
        secret = published["secret"].id
        comment = client.post(anchor_url(published, f"issues/{secret}/comments/"), {"comment_html": "x"}, format="json")
        assert comment.status_code == status.HTTP_404_NOT_FOUND
        reaction = client.post(anchor_url(published, f"issues/{secret}/reactions/"), {"reaction": "🎉"}, format="json")
        assert reaction.status_code == status.HTTP_404_NOT_FOUND
        vote = client.post(anchor_url(published, f"issues/{secret}/votes/"), {"vote": 1}, format="json")
        assert vote.status_code == status.HTTP_404_NOT_FOUND
        assert not IssueComment.objects.filter(issue_id=secret).exists()

    @pytest.mark.django_db
    def test_no_reactions_on_other_projects_comments(self, published, create_user):
        hidden_comment = IssueComment.objects.create(
            issue=published["secret"],
            project=published["secret"].project,
            comment_html="<p>internal</p>",
            actor=create_user,
            access="EXTERNAL",
        )
        _, client = visitor(published)
        url = anchor_url(published, f"comments/{hidden_comment.id}/reactions/")
        assert client.post(url, {"reaction": "👍"}, format="json").status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.django_db
    def test_comment_list_stays_in_the_project(self, published, create_user):
        IssueComment.objects.create(
            issue=published["secret"],
            project=published["secret"].project,
            comment_html="<p>internal</p>",
            actor=create_user,
            access="EXTERNAL",
        )
        response = reader(published).get(anchor_url(published, f"issues/{published['secret'].id}/comments/"))
        assert "internal" not in str(response.data)


@pytest.mark.contract
class TestPublicIntake:
    @pytest.mark.django_db
    def test_submitting_and_listing_requests(self, published):
        _, client = visitor(published)
        url = anchor_url(published, f"intakes/{published['intake'].id}/intake-issues/")
        assert client.post(url, {"issue": {}}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        bad_priority = {"issue": {"name": "Bug", "priority": "panic"}}
        assert client.post(url, bad_priority, format="json").status_code == status.HTTP_400_BAD_REQUEST
        response = client.post(url, {"issue": {"name": "Login fails", "priority": "high"}}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert Issue.objects.filter(project=published["project"], name="Login fails").exists()
        listed = client.get(url)
        assert listed.status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_no_intake_published(self, published):
        DeployBoard.objects.filter(pk=published["board"].pk).update(intake=None)
        _, client = visitor(published)
        url = anchor_url(published, f"intakes/{published['intake'].id}/intake-issues/")
        assert client.post(url, {"issue": {"name": "x"}}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        assert client.get(url).status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestPublicFiles:
    @pytest.mark.django_db
    def test_upload_confirm_delete_restore_and_view(self, published):
        user, client = visitor(published)
        url = f"/api/public/assets/v2/anchor/{published['board'].anchor}/"
        assert (
            client.post(url, {"name": "a.png", "type": "image/png", "entity_type": "NOPE"}, format="json").status_code
            == 400
        )
        assert (
            client.post(
                url, {"name": "a.svg", "type": "image/svg+xml", "entity_type": "COMMENT_DESCRIPTION"}, format="json"
            ).status_code
            == 400
        )
        assert (
            client.post(
                url, {"name": "a.png", "size": "big", "entity_type": "COMMENT_DESCRIPTION"}, format="json"
            ).status_code
            == 400
        )
        response = client.post(
            url,
            {"name": "a.png", "type": "image/png", "size": 100, "entity_type": "COMMENT_DESCRIPTION"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        asset_id = response.data["asset_id"]
        assert reader(published).get(f"{url}{asset_id}/").status_code == status.HTTP_404_NOT_FOUND  # not uploaded yet
        assert client.patch(f"{url}{asset_id}/", {}, format="json").status_code == 204
        viewed = reader(published).get(f"{url}{asset_id}/")
        assert viewed.status_code == status.HTTP_302_FOUND
        # only the uploader can change it
        _, other = visitor(published)
        assert other.delete(f"{url}{asset_id}/").status_code == status.HTTP_404_NOT_FOUND
        assert client.delete(f"{url}{asset_id}/").status_code == 204
        assert client.post(f"{url}restore/{asset_id}/").status_code == 204

    @pytest.mark.django_db
    def test_only_description_images_of_the_published_project(self, workspace, published):
        attachment = FileAsset.objects.create(
            attributes={"name": "secret.pdf", "type": "application/pdf"},
            asset="x/secret.pdf",
            workspace=workspace,
            project=published["project"],
            is_uploaded=True,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        )
        response = reader(published).get(f"/api/public/assets/v2/anchor/{published['board'].anchor}/{attachment.id}/")
        assert response.status_code == status.HTTP_404_NOT_FOUND


GROUPS = [
    "state_id",
    "priority",
    "state__group",
    "labels__id",
    "assignees__id",
    "issue_module__module_id",
    "cycle_id",
    "project_id",
    "target_date",
    "start_date",
    "created_by",
]


@pytest.mark.contract
class TestPublicBoardGrouping:
    @pytest.mark.django_db
    @pytest.mark.parametrize("group_by", GROUPS)
    def test_every_grouping_shows_only_this_project(self, published, group_by):
        response = reader(published).get(anchor_url(published, "issues/"), {"group_by": group_by})
        assert response.status_code == 200, (group_by, response.data)
        assert "Visible" in str(response.data) and "Secret" not in str(response.data)

    @pytest.mark.django_db
    @pytest.mark.parametrize("sub_group_by", ["priority", "labels__id", "assignees__id"])
    def test_sub_grouping(self, published, sub_group_by):
        params = {"group_by": "state_id", "sub_group_by": sub_group_by}
        response = reader(published).get(anchor_url(published, "issues/"), params)
        assert response.status_code == 200
        same = reader(published).get(
            anchor_url(published, "issues/"), {"group_by": "priority", "sub_group_by": "priority"}
        )
        assert same.status_code == 400


@pytest.mark.contract
class TestPublicIntakeRequests:
    def url(self, published, path=""):
        return anchor_url(published, f"intakes/{published['intake'].id}/intake-issues/{path}")

    @pytest.mark.django_db
    def test_submit_list_and_edit_own_request(self, published):
        _, client = visitor(published)
        created = client.post(self.url(published), {"issue": {"name": "Dark mode", "priority": "low"}}, format="json")
        assert created.status_code == 200, created.data
        listed = client.get(self.url(published))
        assert listed.status_code == 200 and "Dark mode" in str(listed.data)
        intake_issue = IntakeIssue.objects.get(issue_id=created.data["id"])
        edited = client.patch(
            self.url(published, f"{intake_issue.id}/"), {"issue": {"name": "Dark theme"}}, format="json"
        )
        assert edited.status_code == 200, edited.data
        assert Issue.all_objects.get(pk=created.data["id"]).name == "Dark theme"

    @pytest.mark.django_db
    def test_refusals(self, published):
        _, client = visitor(published)
        url = self.url(published)
        assert client.post(url, {"issue": {}}, format="json").status_code == 400
        assert client.post(url, {"issue": {"name": "x", "priority": "panic"}}, format="json").status_code == 400
        created = client.post(url, {"issue": {"name": "Mine"}}, format="json")
        intake_issue = IntakeIssue.objects.get(issue_id=created.data["id"])
        _, other = visitor(published)
        response = other.patch(self.url(published, f"{intake_issue.id}/"), {"issue": {"name": "Hacked"}}, format="json")
        assert response.status_code == 400
        assert Issue.all_objects.get(pk=created.data["id"]).name == "Mine"
        assert APIClient().post(url, {"issue": {"name": "anon"}}, format="json").status_code in (401, 403)

    @pytest.mark.django_db
    def test_switched_off_intake(self, published):
        DeployBoard.objects.filter(pk=published["board"].pk).update(intake=None)
        _, client = visitor(published)
        assert client.get(self.url(published)).status_code == 400
        assert client.post(self.url(published), {"issue": {"name": "x"}}, format="json").status_code == 400


@pytest.mark.contract
class TestPublicRequestsArePrivate:
    def url(self, published, path=""):
        return anchor_url(published, f"intakes/{published['intake'].id}/intake-issues/{path}")

    @pytest.mark.django_db
    def test_visitors_see_and_remove_only_their_own(self, published):
        _, mine = visitor(published)
        _, theirs = visitor(published)
        created = mine.post(self.url(published), {"issue": {"name": "Salary complaint"}}, format="json")
        intake_issue = IntakeIssue.objects.get(issue_id=created.data["id"])
        assert "Salary complaint" in str(mine.get(self.url(published)).data)
        assert "Salary complaint" not in str(theirs.get(self.url(published)).data)
        assert mine.get(self.url(published, f"{intake_issue.id}/")).status_code == 200
        assert theirs.get(self.url(published, f"{intake_issue.id}/")).status_code == 404
        assert theirs.delete(self.url(published, f"{intake_issue.id}/")).status_code == 400
        assert mine.delete(self.url(published, f"{intake_issue.id}/")).status_code == 204
        assert not IntakeIssue.objects.filter(pk=intake_issue.pk).exists()

    @pytest.mark.django_db
    def test_another_intake_is_refused(self, published):
        _, client = visitor(published)
        other = anchor_url(published, f"intakes/{uuid4()}/intake-issues/{uuid4()}/")
        assert client.get(other).status_code == 400
        assert client.delete(other).status_code == 400


@pytest.mark.contract
class TestPublicFileLinks:
    @pytest.mark.django_db
    def test_unpublished_boards_and_bad_links(self, published, workspace):
        from plane.db.models import FileAsset, IssueComment

        user, client = visitor(published)
        missing = "/api/public/assets/v2/anchor/no-such-board/"
        assert client.post(missing, {"name": "a.png", "type": "image/png", "size": 1}, format="json").status_code == 404
        assert client.patch(f"{missing}{uuid4()}/", {}, format="json").status_code == 404
        assert client.delete(f"{missing}{uuid4()}/").status_code == 404
        assert client.post(f"{missing}{uuid4()}/bulk/", {"asset_ids": [str(uuid4())]}, format="json").status_code == 404
        anchor = published["board"].anchor
        comment = IssueComment.objects.create(
            issue=published["issue"],
            project=published["project"],
            workspace=workspace,
            comment_html="<p>x</p>",
            actor=user,
        )
        bulk = f"/api/public/assets/v2/anchor/{anchor}/{comment.id}/bulk/"
        assert client.post(bulk, {"asset_ids": []}, format="json").status_code == 400
        assert client.post(bulk, {"asset_ids": [str(uuid4())]}, format="json").status_code == 404
        asset = FileAsset.objects.create(
            attributes={"name": "a.png"},
            asset="a.png",
            workspace=workspace,
            project=published["project"],
            entity_type="COMMENT_DESCRIPTION",
        )
        FileAsset.objects.filter(pk=asset.pk).update(created_by=user)
        hidden_comment = IssueComment.objects.create(
            issue=published["secret"],
            project=published["secret"].project,
            workspace=workspace,
            comment_html="<p>x</p>",
            actor=user,
        )
        elsewhere = f"/api/public/assets/v2/anchor/{anchor}/{hidden_comment.id}/bulk/"
        assert client.post(elsewhere, {"asset_ids": [str(asset.id)]}, format="json").status_code == 404
        assert client.post(bulk, {"asset_ids": [str(asset.id)]}, format="json").status_code == 204
        assert FileAsset.objects.get(pk=asset.pk).comment_id == comment.id


@pytest.mark.contract
class TestSwitchedOffAfterTheFact:
    """Turning comments or reactions off also stops editing and removing what's already there."""

    @pytest.mark.django_db
    def test_existing_comments_and_reactions_are_frozen(self, published):
        user, client = visitor(published)
        issue = published["issue"].id
        comments = anchor_url(published, f"issues/{issue}/comments/")
        comment = client.post(comments, {"comment_html": "<p>Hi</p>"}, format="json").data["id"]
        reactions = anchor_url(published, f"issues/{issue}/reactions/")
        assert client.post(reactions, {"reaction": "🎉"}, format="json").status_code == 201
        comment_reactions = anchor_url(published, f"comments/{comment}/reactions/")
        assert client.post(comment_reactions, {"reaction": "👍"}, format="json").status_code == 201

        DeployBoard.objects.filter(pk=published["board"].pk).update(
            is_comments_enabled=False, is_reactions_enabled=False
        )
        assert client.patch(f"{comments}{comment}/", {"comment_html": "<p>x</p>"}, format="json").status_code == 400
        assert client.delete(f"{comments}{comment}/").status_code == 400
        assert client.delete(f"{reactions}🎉/").status_code == 400
        assert client.post(comment_reactions, {"reaction": "❤️"}, format="json").status_code == 400
        assert client.delete(f"{comment_reactions}👍/").status_code == 400

    @pytest.mark.django_db
    def test_bad_bodies(self, published):
        _, client = visitor(published)
        issue = published["issue"].id
        comments = anchor_url(published, f"issues/{issue}/comments/")
        assert client.post(comments, {"comment_html": "<p>x</p>", "access": "NOPE"}, format="json").status_code == 400
        reactions = anchor_url(published, f"issues/{issue}/reactions/")
        assert client.post(reactions, {}, format="json").status_code == 400
