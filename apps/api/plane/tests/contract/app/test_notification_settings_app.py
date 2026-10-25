"""
Admin-managed notification settings: the workspace policy (which kinds of event send in-app notifications and emails)
and each member's settings, managed only by workspace admins, one by one or in bulk; and the notification tasks
obeying both.
"""

# Python imports
import json
import uuid

# Third party imports
import pytest
from rest_framework.test import APIClient

# Module imports
from plane.bgtasks.mention_notification_task import page_mention_notifications
from plane.bgtasks.notification_task import notifications
from plane.db.models import (
    EmailNotificationLog,
    Issue,
    IssueSubscriber,
    Notification,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    State,
    User,
    UserNotificationPreference,
    WorkspaceActivityLog,
    WorkspaceMember,
)


def make_user(prefix):
    uid = uuid.uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}", first_name=prefix, display_name=prefix
    )
    UserNotificationPreference.objects.get_or_create(user=user)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def mention(user):
    return f'<mention-component entity_name="user_mention" entity_identifier="{user.id}"></mention-component>'


@pytest.fixture
def team(db, workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    UserNotificationPreference.objects.get_or_create(user=create_user)
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20)
    people = {"admin": create_user, "project": project}
    for name in ("hana", "dawit", "sara"):
        user = make_user(name)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        ProjectMember.objects.create(workspace=workspace, project=project, member=user, role=15)
        people[name] = user
    return people


def url(workspace):
    return f"/api/workspaces/{workspace.slug}/notification-settings/"


@pytest.mark.contract
class TestAdminNotificationSettings:
    @pytest.mark.django_db
    def test_admins_see_the_policy_and_every_members_settings(self, workspace, team):
        data = client_for(team["admin"]).get(url(workspace)).json()
        assert data["categories"] == ["property_change", "state_change", "issue_completed", "comment", "mention"]
        assert all(data["policy"]["in_app"].values()) and all(data["policy"]["email"].values())
        hana = next(member for member in data["members"] if member["id"] == str(team["hana"].id))
        assert all(hana["preferences"].values())

    @pytest.mark.django_db
    def test_only_admins_can_see_or_change_them_and_members_cant_change_their_own(self, workspace, team):
        hana = client_for(team["hana"])
        assert hana.get(url(workspace)).status_code == 403
        assert (
            hana.patch(url(workspace), {"all": True, "preferences": {"mention": False}}, format="json").status_code
            == 403
        )
        own = hana.patch("/api/users/me/notification-preferences/", {"comment": False}, format="json")
        assert own.status_code == 403 and own.json()["code"] == "NOTIFICATION_SETTINGS_MANAGED_BY_ADMIN"
        assert UserNotificationPreference.objects.get(user=team["hana"]).comment is True
        mine = hana.get("/api/users/me/notification-preferences/").json()
        assert mine["managed_by_admin"] is True and mine["comment"] is True

    @pytest.mark.django_db
    def test_admins_change_the_policy_and_members_one_by_one_or_in_bulk(self, workspace, team):
        admin = client_for(team["admin"])
        policy = admin.patch(url(workspace), {"policy": {"email": {"comment": False}}}, format="json").json()
        assert policy["policy"]["email"]["comment"] is False and policy["policy"]["in_app"]["comment"] is True
        assert policy["policy"]["email"]["mention"] is True

        one = admin.patch(
            url(workspace),
            {"member_ids": [str(team["hana"].id)], "preferences": {"state_change": False}},
            format="json",
        )
        assert one.status_code == 200
        assert UserNotificationPreference.objects.get(user=team["hana"]).state_change is False
        assert UserNotificationPreference.objects.get(user=team["dawit"]).state_change is True

        bulk = admin.patch(
            url(workspace),
            {"member_ids": [str(team["dawit"].id), str(team["sara"].id)], "preferences": {"mention": False}},
            format="json",
        )
        assert bulk.json()["changed"] == 2
        assert not UserNotificationPreference.objects.get(user=team["sara"]).mention

        everyone = admin.patch(url(workspace), {"all": True, "preferences": {"mention": True}}, format="json")
        assert everyone.status_code == 200
        assert UserNotificationPreference.objects.filter(mention=False).count() == 0
        assert WorkspaceActivityLog.objects.filter(workspace=workspace, resource_type="notification settings").exists()

    @pytest.mark.django_db
    def test_bad_requests_are_refused(self, workspace, team):
        admin = client_for(team["admin"])
        outsider = make_user("outsider")
        for body in (
            {"policy": {"sms": {"comment": False}}},
            {"policy": {"email": {"weather": False}}},
            {"policy": {"email": {"comment": "no"}}},
            {"member_ids": [str(outsider.id)], "preferences": {"comment": False}},
            {"member_ids": [], "preferences": {"comment": False}},
            {"all": True, "preferences": {}},
            {},
        ):
            assert admin.patch(url(workspace), body, format="json").status_code == 400, body


@pytest.mark.contract
class TestNotificationsObeyTheSettings:
    def issue(self, team):
        state = State.objects.create(name="Todo", project=team["project"], group="unstarted")
        return Issue.objects.create(name="Pay", project=team["project"], state=state)

    def run(self, team, issue, field, description="<p></p>", new_value=""):
        activity = {
            "id": str(uuid.uuid4()),
            "verb": "updated",
            "field": field,
            "actor_id": str(team["admin"].id),
            "new_value": new_value,
            "old_value": "",
            "issue_detail": {"id": str(issue.id)},
            "comment": f"changed {field}",
        }
        notifications(
            type="issue.activity.updated",
            issue_id=str(issue.id),
            project_id=str(team["project"].id),
            actor_id=str(team["admin"].id),
            subscriber=False,
            issue_activities_created=json.dumps([activity]),
            requested_data=json.dumps({"description_html": description}),
            current_instance=json.dumps({"description_html": "<p></p>"}),
        )

    @pytest.mark.django_db
    def test_subscribers_get_only_what_the_policy_and_their_settings_allow(self, workspace, team):
        issue = self.issue(team)
        for name in ("hana", "dawit"):
            IssueSubscriber.objects.create(issue=issue, project=team["project"], subscriber=team[name])
        admin = client_for(team["admin"])
        admin.patch(
            url(workspace),
            {"member_ids": [str(team["dawit"].id)], "preferences": {"property_change": False}},
            format="json",
        )
        self.run(team, issue, "priority", new_value="high")
        assert Notification.objects.filter(receiver=team["hana"]).count() == 1
        assert EmailNotificationLog.objects.filter(receiver=team["hana"]).count() == 1
        assert not Notification.objects.filter(receiver=team["dawit"]).exists()
        assert not EmailNotificationLog.objects.filter(receiver=team["dawit"]).exists()

        # emails about property changes switched off for the workspace: in-app only
        admin.patch(url(workspace), {"policy": {"email": {"property_change": False}}}, format="json")
        self.run(team, issue, "priority", new_value="low")
        assert Notification.objects.filter(receiver=team["hana"]).count() == 2
        assert EmailNotificationLog.objects.filter(receiver=team["hana"]).count() == 1

    @pytest.mark.django_db
    def test_mention_emails_go_to_the_person_mentioned(self, workspace, team):
        issue = self.issue(team)
        # dawit only watches the work item; hana is mentioned in its description
        IssueSubscriber.objects.create(issue=issue, project=team["project"], subscriber=team["dawit"])
        self.run(team, issue, "description", description=f"<p>{mention(team['hana'])} please check</p>")
        assert EmailNotificationLog.objects.filter(
            receiver=team["hana"], data__issue_activity__field="mention"
        ).exists()
        assert not EmailNotificationLog.objects.filter(
            receiver=team["dawit"], data__issue_activity__field="mention"
        ).exists()

    @pytest.mark.django_db
    def test_page_mentions_follow_the_settings(self, workspace, team):
        page = Page.objects.create(workspace=workspace, owned_by=team["admin"], access=Page.PUBLIC_ACCESS, name="Plan")
        ProjectPage.objects.create(workspace=workspace, project=team["project"], page=page)
        client_for(team["admin"]).patch(
            url(workspace), {"member_ids": [str(team["sara"].id)], "preferences": {"mention": False}}, format="json"
        )
        html = f"<p>{mention(team['hana'])} {mention(team['sara'])}</p>"
        page_mention_notifications(str(page.id), str(team["project"].id), str(team["admin"].id), html)
        assert Notification.objects.filter(receiver=team["hana"], entity_name="page").exists()
        assert not Notification.objects.filter(receiver=team["sara"]).exists()

        client_for(team["admin"]).patch(url(workspace), {"policy": {"in_app": {"mention": False}}}, format="json")
        page2 = Page.objects.create(workspace=workspace, owned_by=team["admin"], access=Page.PUBLIC_ACCESS, name="Two")
        ProjectPage.objects.create(workspace=workspace, project=team["project"], page=page2)
        page_mention_notifications(str(page2.id), str(team["project"].id), str(team["admin"].id), html)
        assert not Notification.objects.filter(receiver=team["hana"], entity_identifier=page2.id).exists()
