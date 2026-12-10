"""Member profile pages: what a colleague's work items, stats and activity show, and to whom (guests see less)."""

from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueSubscriber,
    Profile,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    cache.clear()
    yield
    cache.clear()


def person(workspace, project, role, name):
    uid = uuid4().hex[:6]
    user = User.objects.create(email=f"{name}-{uid}@eaglelionsystems.com", username=f"{name}_{uid}", first_name=name)
    Profile.objects.get_or_create(user=user)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


def item(project, state, name, author, assignee):
    issue = Issue.objects.create(name=name, project=project, state=state)
    Issue.objects.filter(pk=issue.pk).update(created_by=author)
    IssueAssignee.objects.create(issue=issue, assignee=assignee, project=project, workspace=project.workspace)
    return issue


@pytest.fixture
def team(db, workspace, create_user):
    project = Project.objects.create(
        name="Payroll", identifier="PAY", workspace=workspace, guest_view_all_features=False
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    dawit, dawit_client = person(workspace, project, 15, "dawit")
    meron, meron_client = person(workspace, project, 5, "meron")
    secret = item(project, state, "Salary review", dawit, dawit)
    shared = item(project, state, "Meron's request", meron, dawit)
    IssueActivity.objects.create(
        issue=secret, project=project, workspace=workspace, actor=dawit, verb="updated", field="name", comment="renamed"
    )
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    return {
        "workspace": workspace,
        "project": project,
        "dawit": dawit,
        "dawit_client": dawit_client,
        "meron": meron,
        "meron_client": meron_client,
        "admin": admin,
        "secret": secret,
        "shared": shared,
        "base": f"/api/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestWhatAColleaguesProfileShows:
    @pytest.mark.django_db
    def test_work_items(self, team):
        url = f"{team['base']}/user-issues/{team['dawit'].id}/"
        everything = str(team["admin"].get(url).data)
        assert "Salary review" in everything and "Meron's request" in everything
        guest_view = team["meron_client"].get(url)
        assert guest_view.status_code == 200
        assert "Meron's request" in str(guest_view.data) and "Salary review" not in str(guest_view.data)

    @pytest.mark.django_db
    def test_grouping(self, team):
        url = f"{team['base']}/user-issues/{team['dawit'].id}/"
        for params in ({"group_by": "priority"}, {"group_by": "state_id", "sub_group_by": "priority"}):
            response = team["admin"].get(url, params)
            assert response.status_code == 200, (params, response.data)
        assert team["admin"].get(url, {"group_by": "priority", "sub_group_by": "priority"}).status_code == 400

    @pytest.mark.django_db
    def test_stats(self, team):
        url = f"{team['base']}/user-stats/{team['dawit'].id}/"
        assert team["admin"].get(url).data["assigned_issues"] == 2
        assert team["meron_client"].get(url).data["assigned_issues"] == 1

    @pytest.mark.django_db
    def test_subscribed_count_matches_the_subscribed_list(self, team):
        """The summary's "subscribed" number counts the work items the Subscribed tab lists."""
        dawit, project = team["dawit"], team["project"]
        for issue in (team["secret"], team["shared"]):
            IssueSubscriber.objects.create(issue=issue, subscriber=dawit, project=project, workspace=project.workspace)
        # an unsubscribed item doesn't count
        old = Issue.objects.create(name="Old news", project=project, state=team["secret"].state)
        IssueSubscriber.objects.create(issue=old, subscriber=dawit, project=project, workspace=project.workspace)
        IssueSubscriber.objects.filter(issue=old).delete()

        stats = f"{team['base']}/user-stats/{dawit.id}/"
        listed = team["admin"].get(f"{team['base']}/user-issues/{dawit.id}/", {"subscriber": str(dawit.id)})
        assert team["admin"].get(stats).data["subscribed_issues"] == 2
        assert "Salary review" in str(listed.data) and "Meron's request" in str(listed.data)
        assert "Old news" not in str(listed.data)
        # a guest who sees only what they created counts only that
        assert team["meron_client"].get(stats).data["subscribed_issues"] == 1

    @pytest.mark.django_db
    def test_activity(self, team):
        url = f"{team['base']}/user-activity/{team['dawit'].id}/"
        assert "renamed" in str(team["admin"].get(url).data)
        guest = team["meron_client"].get(url)
        assert guest.status_code in (200, 403)
        assert "renamed" not in str(guest.data)

    @pytest.mark.django_db
    def test_profile_page(self, team):
        url = f"{team['base']}/user-profile/{team['dawit'].id}/"
        member_view = team["admin"].get(url).data
        assert member_view["user_data"]["first_name"] == "dawit" and member_view["project_data"]
        assert team["meron_client"].get(url).data["project_data"] == []
        stranger = User.objects.create(email="s@elsewhere.test", username="s_elsewhere")
        assert team["admin"].get(f"{team['base']}/user-profile/{stranger.id}/").status_code == 404

    @pytest.mark.django_db
    def test_project_cards_count_only_their_current_work(self, team):
        """A project card's overdue and assigned numbers match the work the person has now."""
        from datetime import timedelta

        from django.utils import timezone

        dawit, project, state = team["dawit"], team["project"], team["secret"].state
        late = timezone.localdate() - timedelta(days=2)
        Issue.objects.filter(pk__in=[team["secret"].pk, team["shared"].pk]).update(target_date=late)
        # moved off dawit, deleted, and still in Intake: none of them are his overdue work
        moved = item(project, state, "Handed to someone else", dawit, dawit)
        IssueAssignee.objects.filter(issue=moved, assignee=dawit).delete()
        gone = item(project, state, "Deleted", dawit, dawit)
        intake = State.objects.create(name="Intake", project=project, workspace=project.workspace, group="triage")
        triaged = item(project, intake, "Still in intake", dawit, dawit)
        Issue.objects.filter(pk__in=[moved.pk, gone.pk, triaged.pk]).update(target_date=late)
        gone.delete()
        card = team["admin"].get(f"{team['base']}/user-profile/{dawit.id}/").data["project_data"][0]
        assert card["overdue_issues"] == 2 and card["assigned_issues"] == 2


@pytest.mark.contract
class TestMyWorkspaceExtras:
    @pytest.mark.django_db
    def test_last_visited_workspace(self, team):
        client, dawit = team["dawit_client"], team["dawit"]
        url = "/api/users/last-visited-workspace/"
        assert client.get(url).data == {"project_details": [], "workspace_details": {}}
        Profile.objects.filter(user=dawit).update(last_workspace_id=team["workspace"].id)
        found = client.get(url)
        assert found.status_code == 200 and found.data["workspace_details"]["slug"] == team["workspace"].slug
        assert [str(p["project"]["id"]) for p in found.data["project_details"]] == [str(team["project"].id)]
        # a workspace they were removed from isn't offered
        WorkspaceMember.objects.filter(member=dawit).update(is_active=False)
        assert client.get(url).data["workspace_details"] == {}
        other = Workspace.objects.create(name="Other", slug=f"other-{uuid4().hex[:6]}", owner=team["dawit"])
        Profile.objects.filter(user=dawit).update(last_workspace_id=other.id)
        assert client.get(url).data["workspace_details"] == {}

    @pytest.mark.django_db
    def test_display_properties_and_graphs(self, team):
        client, base = team["dawit_client"], team["base"]
        assert client.get(f"{base}/user-properties/").status_code == 200
        changed = client.patch(f"{base}/user-properties/", {"display_filters": {"group_by": "state"}}, format="json")
        assert changed.status_code == 200 and changed.data["display_filters"]["group_by"] == "state"
        slug = team["workspace"].slug
        assert client.get(f"/api/users/me/workspaces/{slug}/activity-graph/").status_code == 200
        assert client.get(f"/api/users/me/workspaces/{slug}/issues-completed-graph/", {"month": 1}).status_code == 200
