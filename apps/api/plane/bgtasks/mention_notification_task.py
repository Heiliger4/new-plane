"""
In-app notifications for people mentioned (@name) outside work items: in pages and in teamspace discussions.
Work item descriptions and comments are handled by notification_task.

Only newly added mentions notify (an edit that keeps a mention doesn't notify again), never the author, and only
people who can open what they were mentioned in: active members of the project, and for a private page only its
owner and the people it is shared with; teamspace discussions are for non-guest members.
"""

# Python imports
import logging

# Third party imports
from bs4 import BeautifulSoup
from celery import shared_task

# Module imports
from plane.utils import notification_policy
from plane.utils.telegram import queue_mention_notifications
from plane.db.models import (
    Notification,
    Page,
    PageShareMember,
    ProjectMember,
    ProjectTeamComment,
    User,
)

logger = logging.getLogger("plane.worker")

PAGE_SENDER = "in_app:page:mentioned"
TEAMSPACE_COMMENT_SENDER = "in_app:project_team_comment:mentioned"
EXCERPT_CHARS = 180
# the editor's blocks a mention can sit in; the excerpt is the block around the mention
BLOCK_TAGS = ["p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "td", "th"]
MEMBER_ROLE = 15


def user_mentions(html):
    """The ids of the users mentioned in a piece of editor HTML."""
    if not html:
        return set()
    soup = BeautifulSoup(html, "html.parser")
    return {
        str(tag.get("entity_identifier"))
        for tag in soup.find_all("mention-component", attrs={"entity_name": "user_mention"})
        if tag.get("entity_identifier")
    }


def new_mentions(new_html, old_html, actor_id):
    """Mentions in the new HTML that weren't in the old one, without the author."""
    return user_mentions(new_html) - user_mentions(old_html) - {str(actor_id)}


def _shorten(text):
    text = " ".join(str(text or "").split())
    return text if len(text) <= EXCERPT_CHARS else text[: EXCERPT_CHARS - 1].rstrip() + "…"


def mention_excerpt(html, receiver_id, names):
    """The text of the block where the person is mentioned, with mentions written as @name."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("mention-component", attrs={"entity_name": "user_mention"}):
        tag.string = f"@{names.get(str(tag.get('entity_identifier')), 'someone')}"
    target = soup.find("mention-component", attrs={"entity_name": "user_mention", "entity_identifier": receiver_id})
    block = target.find_parent(BLOCK_TAGS) if target is not None else None
    return _shorten((block or soup).get_text(" ", strip=True))


def _display_names(user_ids):
    return {str(pk): name for pk, name in User.objects.filter(pk__in=user_ids).values_list("id", "display_name")}


def _already_notified(entity_name, entity_identifier, sender, receiver_ids):
    """
    People who still have an unread notice for this page. The editor saves continuously, so removing and re-adding a
    mention while typing would otherwise notify again each time.
    """
    return {
        str(receiver)
        for receiver in Notification.objects.filter(
            entity_name=entity_name,
            entity_identifier=entity_identifier,
            sender=sender,
            receiver_id__in=receiver_ids,
            read_at__isnull=True,
            archived_at__isnull=True,
        ).values_list("receiver_id", flat=True)
    }


def _active_project_members(project_id, user_ids, min_role=None):
    members = ProjectMember.objects.filter(
        project_id=project_id, member_id__in=user_ids, is_active=True, member__is_active=True
    )
    if min_role is not None:
        members = members.filter(role__gte=min_role)
    return {str(member_id) for member_id in members.values_list("member_id", flat=True)}


def _policy_allows(workspace_id, receivers):
    """Those the workspace's notification policy and their own (admin-managed) settings let hear about mentions."""
    policy = notification_policy.policy_for(workspace_id)
    return {
        receiver
        for receiver in receivers
        if notification_policy.allows(policy, notification_policy.preferences_for(receiver), "in_app", "mention")
    }


def page_mention_receivers(page, project_id, mentioned):
    """Of the people mentioned, those who can open the page."""
    receivers = _active_project_members(project_id, mentioned)
    if page.access == Page.PRIVATE_ACCESS:
        shared_with = {
            str(user_id)
            for user_id in PageShareMember.objects.filter(page=page, user_id__in=receivers).values_list(
                "user_id", flat=True
            )
        }
        receivers = {user for user in receivers if user == str(page.owned_by_id) or user in shared_with}
    return receivers


@shared_task
def page_mention_notifications(page_id, project_id, actor_id, new_html, old_html=None):
    """Notify people newly mentioned in a page."""
    try:
        mentioned = new_mentions(new_html, old_html, actor_id)
        if not mentioned:
            return 0
        page = Page.objects.filter(pk=page_id).first()
        actor = User.objects.filter(pk=actor_id).first()
        if page is None or actor is None or page.archived_at:
            return 0
        receivers = page_mention_receivers(page, project_id, mentioned)
        receivers -= _already_notified("page", page.id, PAGE_SENDER, receivers)
        receivers = _policy_allows(page.workspace_id, receivers)
        if not receivers:
            return 0
        names = _display_names(user_mentions(new_html))
        excerpts = {receiver: mention_excerpt(new_html, receiver, names) for receiver in receivers}
        page_name = page.name or "Untitled"
        notifications = [
            Notification(
                workspace_id=page.workspace_id,
                project_id=project_id,
                sender=PAGE_SENDER,
                triggered_by_id=actor.id,
                receiver_id=receiver,
                entity_identifier=page.id,
                entity_name="page",
                title=f"{actor.display_name} mentioned you in the page {page_name}",
                message_stripped=excerpts[receiver],
                data={
                    "mention": {
                        "kind": "page",
                        "project_id": str(project_id),
                        "page_id": str(page.id),
                        "name": page_name,
                        "excerpt": excerpts[receiver],
                    }
                },
            )
            for receiver in receivers
        ]
        Notification.objects.bulk_create(notifications, batch_size=100)
        queue_mention_notifications(notifications)
        return len(notifications)
    except Exception as error:
        logger.exception("Page mention notifications failed: %s", error)
        return 0


@shared_task
def teamspace_comment_mention_notifications(comment_id, actor_id, old_html=None):
    """Notify people newly mentioned in a teamspace discussion comment."""
    try:
        comment = ProjectTeamComment.objects.select_related("team").filter(pk=comment_id).first()
        if comment is None:
            return 0
        mentioned = new_mentions(comment.comment_html, old_html, actor_id)
        if not mentioned:
            return 0
        actor = User.objects.filter(pk=actor_id).first()
        if actor is None:
            return 0
        # the discussion is open to the project's admins and members, not its guests
        receivers = _active_project_members(comment.project_id, mentioned, min_role=MEMBER_ROLE)
        receivers = _policy_allows(comment.workspace_id, receivers)
        if not receivers:
            return 0
        excerpt = _shorten(comment.comment_stripped)
        team_name = comment.team.name
        notifications = [
            Notification(
                workspace_id=comment.workspace_id,
                project_id=comment.project_id,
                sender=TEAMSPACE_COMMENT_SENDER,
                triggered_by_id=actor.id,
                receiver_id=receiver,
                entity_identifier=comment.team_id,
                entity_name="project_team",
                title=f"{actor.display_name} mentioned you in the {team_name} teamspace discussion",
                message_stripped=excerpt,
                data={
                    "mention": {
                        "kind": "teamspace_comment",
                        "project_id": str(comment.project_id),
                        "teamspace_id": str(comment.team_id),
                        "comment_id": str(comment.id),
                        "name": team_name,
                        "excerpt": excerpt,
                    }
                },
            )
            for receiver in receivers
        ]
        Notification.objects.bulk_create(notifications, batch_size=100)
        queue_mention_notifications(notifications)
        return len(notifications)
    except Exception as error:
        logger.exception("Teamspace comment mention notifications failed: %s", error)
        return 0
