"""
Who hears about defects, and how: the people a defect is assigned to are told in the app (a notification that opens
the defect), by email and on Telegram, each as the workspace's notification policy allows for "defect" (Workspace
settings, Notifications). Sending never raises: a notification problem can't undo the saved defect.
"""

# Python imports
import logging

# Module imports
from plane.db.models import Notification, QaBug
from plane.utils import notification_policy
from plane.utils.deadlines.notify import app_url

logger = logging.getLogger("plane.worker")

SENDER = "defect"
ENTITY = "qa_bug"


def defect_url(bug):
    return app_url(f"{bug.workspace.slug}/projects/{bug.project_id}/qa/defects/bugs/{bug.id}")


def defect_assigned(bug_id, receiver_ids, actor_id=None):
    """Tell each receiver (not the person who assigned it) that a defect is now theirs, on every allowed channel."""
    try:
        receivers = sorted({str(user_id) for user_id in receiver_ids if user_id} - {str(actor_id)})
        if not receivers:
            return 0
        bug = QaBug.objects.select_related("workspace", "project", "tracker", "created_by").get(pk=bug_id)
        actor = bug.created_by if actor_id and str(bug.created_by_id) == str(actor_id) else None
        if actor_id and actor is None:
            from plane.db.models import User

            actor = User.objects.filter(pk=actor_id).first()
        who = (actor.display_name or actor.first_name) if actor else "Someone"
        key = f"{bug.tracker.prefix}-{bug.number}"
        noun = "ticket" if bug.tracker.is_helpdesk else "defect"
        text = f"{who} assigned you the {noun} {key}: {bug.title}"
        url = defect_url(bug)
        policy = notification_policy.policy_for(bug.workspace_id)
        category = notification_policy.DEFECT

        if policy["in_app"].get(category, True):
            Notification.objects.bulk_create(
                [
                    Notification(
                        workspace_id=bug.workspace_id,
                        project_id=bug.project_id,
                        receiver_id=receiver,
                        triggered_by=actor,
                        entity_identifier=bug.id,
                        entity_name=ENTITY,
                        sender=SENDER,
                        title=text,
                        data={
                            "defect": {
                                "id": str(bug.id),
                                "project_id": str(bug.project_id),
                                "key": key,
                                "title": bug.title,
                                "tracker": bug.tracker.name,
                                "noun": noun,
                            }
                        },
                    )
                    for receiver in receivers
                ]
            )

        from plane.bgtasks.deadline_task import send_deadline_email, send_deadline_telegram

        footer = (
            "Defects assigned to you. Workspace admins choose which of these are emailed in Workspace settings, "
            "Notifications."
        )
        heading = "🐞  <b>Ticket assigned to you</b>" if noun == "ticket" else "🐞  <b>Defect assigned to you</b>"
        for receiver in receivers:
            if policy["email"].get(category, True):
                send_deadline_email.delay(receiver, f"{key}: {bug.title}", text, url, footer)
            if policy["telegram"].get(category, True):
                send_deadline_telegram.delay(receiver, text, url, heading)
        return len(receivers)
    except Exception:  # noqa: BLE001 - never undo the defect that triggered it
        logger.exception("Defect notification failed")
        return 0
