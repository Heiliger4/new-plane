"""
Mention notifications outside work items: @mentions in pages and in teamspace discussions reach the people
mentioned (and only those who can open the content), show in the notification center with the work item ones, and
count towards the unread mentions.
"""

# Python imports
import uuid
from unittest import mock

# Third party imports
import pytest
from rest_framework.test import APIClient

# Module imports
from plane.bgtasks.mention_notification_task import (
    PAGE_SENDER,
    TEAMSPACE_COMMENT_SENDER,
    page_mention_notifications,
    teamspace_comment_mention_notifications,
)
from plane.db.models import (
    Notification,
    Page,
    PageShareMember,
    Project,
    ProjectMember,
    ProjectPage,
    ProjectTeam,
    User,
    UserNotificationPreference,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def run_tasks_inline():
    """Mention notifications run straight away; the other background tasks need a broker and aren't under test."""
    with (
        mock.patch("plane.app.views.page.base.page_transaction.delay"),
        mock.patch("plane.app.views.page.base.recent_visited_task.delay"),
        mock.patch(
            "plane.app.views.page.base.page_mention_notifications.delay",
            side_effect=lambda **kwargs: page_mention_notifications(**kwargs),
        ),
        mock.patch(
            "plane.app.views.project_team.comments.teamspace_comment_mention_notifications.delay",
            side_effect=lambda **kwargs: teamspace_comment_mention_notifications(**kwargs),
        ),
    ):
        yield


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
def people(db, workspace, create_user):
    """The project's admin (author), two members, a guest, and a workspace member outside the project."""
    project = Project.objects.create(name="Docs", identifier="DOCS", workspace=workspace, teamspace_view=True)
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20)
    result = {"project": project, "author": create_user}
    for key, role, in_project in [
        ("hana", 15, True),
        ("dawit", 15, True),
        ("guest", 5, True),
        ("outsider", 15, False),
    ]:
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        if in_project:
            ProjectMember.objects.create(workspace=workspace, project=project, member=user, role=role)
        result[key] = user
    return result


def new_page(workspace, people, access=Page.PUBLIC_ACCESS):
    page = Page.objects.create(workspace=workspace, owned_by=people["author"], access=access, name="Launch plan")
    ProjectPage.objects.create(workspace=workspace, project=people["project"], page=page)
    return page


def page_url(workspace, people, page):
    return f"/api/workspaces/{workspace.slug}/projects/{people['project'].id}/pages/{page.id}/"


def notices(user, sender=None):
    found = Notification.objects.filter(receiver=user)
    return found.filter(sender=sender) if sender else found


# ---------------------------------------------------------------------------------------------- pages


@pytest.mark.contract
class TestPageMentions:
    @pytest.mark.django_db
    def test_people_mentioned_in_a_page_are_notified_with_where_and_by_whom(self, workspace, people):
        page = new_page(workspace, people)
        html = f"<p>Kickoff</p><p>{mention(people['hana'])} please review the budget</p>"
        response = client_for(people["author"]).patch(
            page_url(workspace, people, page), {"description_html": html}, format="json"
        )
        assert response.status_code == 200

        notice = notices(people["hana"], PAGE_SENDER).get()
        assert notice.entity_name == "page" and notice.entity_identifier == page.id
        assert notice.triggered_by == people["author"] and notice.read_at is None
        assert notice.data["mention"]["kind"] == "page"
        assert notice.data["mention"]["page_id"] == str(page.id)
        assert notice.data["mention"]["project_id"] == str(people["project"].id)
        # the excerpt is the paragraph with the mention, the mention written as @name
        assert notice.data["mention"]["excerpt"] == "@hana please review the budget"
        assert "mentioned you in the page Launch plan" in notice.title
        # nobody else, and never the author
        assert not notices(people["dawit"]).exists()
        assert not notices(people["author"]).exists()

    @pytest.mark.django_db
    def test_saving_again_or_retyping_a_mention_does_not_notify_twice(self, workspace, people):
        page = new_page(workspace, people)
        client = client_for(people["author"])
        with_mention = f"<p>{mention(people['hana'])} hi</p>"
        client.patch(page_url(workspace, people, page), {"description_html": with_mention}, format="json")
        # autosaves of the same text
        client.patch(
            page_url(workspace, people, page), {"description_html": with_mention + "<p>more</p>"}, format="json"
        )
        # the mention removed and typed again while the first notice is still unread
        client.patch(page_url(workspace, people, page), {"description_html": "<p>hi</p>"}, format="json")
        client.patch(page_url(workspace, people, page), {"description_html": with_mention}, format="json")
        assert notices(people["hana"], PAGE_SENDER).count() == 1

        # once read, a new mention is news again
        Notification.objects.filter(receiver=people["hana"]).update(read_at="2026-01-01T00:00:00Z")
        client.patch(page_url(workspace, people, page), {"description_html": "<p>hi</p>"}, format="json")
        client.patch(page_url(workspace, people, page), {"description_html": with_mention}, format="json")
        assert notices(people["hana"], PAGE_SENDER).count() == 2

    @pytest.mark.django_db
    def test_only_people_who_can_open_the_page_are_notified(self, workspace, people):
        # outside the project: can't open it
        page = new_page(workspace, people)
        html = "".join(f"<p>{mention(people[key])}</p>" for key in ("hana", "guest", "outsider"))
        client_for(people["author"]).patch(page_url(workspace, people, page), {"description_html": html}, format="json")
        assert notices(people["hana"]).count() == 1
        assert notices(people["guest"]).count() == 1  # guests can read public pages
        assert not notices(people["outsider"]).exists()

        # a private page: only the people it is shared with
        private = new_page(workspace, people, access=Page.PRIVATE_ACCESS)
        PageShareMember.objects.create(workspace=workspace, page=private, user=people["dawit"])
        html = f"<p>{mention(people['hana'])} {mention(people['dawit'])}</p>"
        client_for(people["author"]).patch(
            page_url(workspace, people, private), {"description_html": html}, format="json"
        )
        assert notices(people["dawit"], PAGE_SENDER).filter(entity_identifier=private.id).count() == 1
        assert not notices(people["hana"], PAGE_SENDER).filter(entity_identifier=private.id).exists()

    @pytest.mark.django_db
    def test_a_new_page_with_mentions_notifies(self, workspace, people):
        response = client_for(people["author"]).post(
            f"/api/workspaces/{workspace.slug}/projects/{people['project'].id}/pages/",
            {"name": "Notes", "description_html": f"<p>{mention(people['dawit'])} owns this</p>"},
            format="json",
        )
        assert response.status_code == 201
        assert notices(people["dawit"], PAGE_SENDER).get().data["mention"]["name"] == "Notes"

    @pytest.mark.django_db
    def test_people_who_left_the_project_or_were_deactivated_are_not_notified(self, workspace, people):
        ProjectMember.objects.filter(member=people["hana"]).update(is_active=False)
        people["dawit"].is_active = False
        people["dawit"].save()
        page = new_page(workspace, people)
        html = f"<p>{mention(people['hana'])} {mention(people['dawit'])}</p>"
        client_for(people["author"]).patch(page_url(workspace, people, page), {"description_html": html}, format="json")
        assert not Notification.objects.exists()


# ---------------------------------------------------------------------------------------------- teamspaces


@pytest.fixture
def teamspace(people):
    return ProjectTeam.objects.create(project=people["project"], name="Frontend", created_by=people["author"])


def comments_url(workspace, people, team, comment_id=None):
    base = f"/api/workspaces/{workspace.slug}/projects/{people['project'].id}/teams/{team.id}/comments/"
    return f"{base}{comment_id}/" if comment_id else base


@pytest.mark.contract
class TestTeamspaceDiscussionMentions:
    @pytest.mark.django_db
    def test_tagged_members_are_notified_and_guests_and_outsiders_are_not(self, workspace, people, teamspace):
        html = f"<p>{mention(people['hana'])} {mention(people['guest'])} {mention(people['outsider'])} standup?</p>"
        response = client_for(people["author"]).post(
            comments_url(workspace, people, teamspace), {"comment_html": html}, format="json"
        )
        assert response.status_code == 201

        notice = notices(people["hana"], TEAMSPACE_COMMENT_SENDER).get()
        assert notice.entity_name == "project_team" and notice.entity_identifier == teamspace.id
        assert notice.data["mention"]["teamspace_id"] == str(teamspace.id)
        assert notice.data["mention"]["comment_id"] == response.json()["id"]
        assert "Frontend teamspace discussion" in notice.title
        # the discussion is closed to guests, and outsiders aren't in the project
        assert not notices(people["guest"]).exists()
        assert not notices(people["outsider"]).exists()
        assert not notices(people["author"]).exists()

    @pytest.mark.django_db
    def test_the_discussion_box_format_survives_sanitizing_and_reads_as_text(self, workspace, people, teamspace):
        # exactly what the teamspace comment box sends: the tag carries "@name" so the plain text stays readable
        html = (
            f'<p>Thanks <mention-component entity_name="user_mention" entity_identifier="{people["hana"].id}">'
            "@hana</mention-component> &lt;b&gt;great&lt;/b&gt;</p>"
        )
        response = client_for(people["author"]).post(
            comments_url(workspace, people, teamspace), {"comment_html": html}, format="json"
        )
        assert response.status_code == 201
        assert "mention-component" in response.json()["comment_html"]
        assert response.json()["comment_stripped"] == "Thanks @hana <b>great</b>"
        assert notices(people["hana"], TEAMSPACE_COMMENT_SENDER).get().data["mention"]["excerpt"] == (
            "Thanks @hana <b>great</b>"
        )

    @pytest.mark.django_db
    def test_editing_a_comment_notifies_only_the_newly_tagged(self, workspace, people, teamspace):
        client = client_for(people["hana"])
        created = client.post(
            comments_url(workspace, people, teamspace),
            {"comment_html": f"<p>{mention(people['dawit'])} ping</p>"},
            format="json",
        ).json()
        client.patch(
            comments_url(workspace, people, teamspace, created["id"]),
            {"comment_html": f"<p>{mention(people['dawit'])} {mention(people['author'])} ping</p>"},
            format="json",
        )
        assert notices(people["dawit"], TEAMSPACE_COMMENT_SENDER).count() == 1
        assert notices(people["author"], TEAMSPACE_COMMENT_SENDER).count() == 1

    @pytest.mark.django_db
    def test_each_new_comment_is_its_own_notification(self, workspace, people, teamspace):
        client = client_for(people["author"])
        for text in ("first", "second"):
            client.post(
                comments_url(workspace, people, teamspace),
                {"comment_html": f"<p>{mention(people['hana'])} {text}</p>"},
                format="json",
            )
        assert notices(people["hana"], TEAMSPACE_COMMENT_SENDER).count() == 2


# ---------------------------------------------------------------------------------------------- notification center


@pytest.mark.contract
class TestNotificationCenter:
    def notifications_url(self, workspace, suffix=""):
        return f"/api/workspaces/{workspace.slug}/users/notifications/{suffix}"

    @pytest.mark.django_db
    def test_mentions_show_under_mentions_with_unread_counts_and_read_state(self, workspace, people, teamspace):
        page = new_page(workspace, people)
        author = client_for(people["author"])
        author.patch(
            page_url(workspace, people, page), {"description_html": f"<p>{mention(people['hana'])}</p>"}, format="json"
        )
        author.post(
            comments_url(workspace, people, teamspace),
            {"comment_html": f"<p>{mention(people['hana'])} hi</p>"},
            format="json",
        )
        hana = client_for(people["hana"])

        listed = hana.get(self.notifications_url(workspace), {"mentioned": "true"}).json()
        assert {item["entity_name"] for item in listed} == {"page", "project_team"}
        assert all(item["is_mentioned_notification"] for item in listed)
        # "All" lists everything, mentions included
        everything = hana.get(self.notifications_url(workspace)).json()
        assert {item["id"] for item in listed} <= {item["id"] for item in everything}

        unread = hana.get(self.notifications_url(workspace, "unread/")).json()
        assert unread["mention_unread_notifications_count"] == 2

        page_notice = next(item for item in listed if item["entity_name"] == "page")
        assert hana.post(self.notifications_url(workspace, f"{page_notice['id']}/read/")).status_code == 200
        assert hana.get(self.notifications_url(workspace, "unread/")).json()["mention_unread_notifications_count"] == 1
        unread_only = hana.get(self.notifications_url(workspace), {"mentioned": "true", "read": "false"}).json()
        assert [item["entity_name"] for item in unread_only] == ["project_team"]

        assert hana.delete(self.notifications_url(workspace, f"{page_notice['id']}/read/")).status_code == 200
        assert hana.get(self.notifications_url(workspace, "unread/")).json()["mention_unread_notifications_count"] == 2

        assert hana.post(self.notifications_url(workspace, "mark-all-read/"), {}, format="json").status_code == 200
        assert hana.get(self.notifications_url(workspace, "unread/")).json()["mention_unread_notifications_count"] == 0

    @pytest.mark.django_db
    def test_people_cannot_see_or_change_someone_elses_notifications(self, workspace, people):
        page = new_page(workspace, people)
        client_for(people["author"]).patch(
            page_url(workspace, people, page), {"description_html": f"<p>{mention(people['hana'])}</p>"}, format="json"
        )
        notice = notices(people["hana"]).get()
        dawit = client_for(people["dawit"])
        assert dawit.get(self.notifications_url(workspace), {"mentioned": "true"}).json() == []
        assert dawit.post(self.notifications_url(workspace, f"{notice.id}/read/")).status_code == 404
        notice.refresh_from_db()
        assert notice.read_at is None


@pytest.mark.contract
class TestInboxTabs:
    @pytest.mark.django_db
    def test_all_includes_mentions_and_mentions_only_mentions(self, workspace, people):
        page = new_page(workspace, people)
        html = f"<p>{mention(people['hana'])} please review</p>"
        client_for(people["author"]).patch(page_url(workspace, people, page), {"description_html": html}, format="json")
        hana = client_for(people["hana"])
        base = f"/api/workspaces/{workspace.slug}/users/notifications/"

        def ids(response):
            body = response.json()
            rows = body.get("results", body) if isinstance(body, dict) else body
            return {row["id"] for row in rows}

        everything = ids(hana.get(base))
        mentions = ids(hana.get(base, {"mentioned": "true"}))
        assert mentions and mentions <= everything
        counts = hana.get(f"{base}unread/").json()
        assert counts["mention_unread_notifications_count"] == 1
        assert counts["total_unread_notifications_count"] >= counts["mention_unread_notifications_count"]
