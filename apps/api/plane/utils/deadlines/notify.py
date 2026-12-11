"""
Who hears about missed deadlines, and how: in the app (a notification that opens the work item), by email and on
Telegram, each as the workspace's notification policy allows for "deadline" (Workspace settings, Notifications).
Sending never raises: a notification problem can't undo a decision that was already saved.
"""

# Python imports
import logging

# Django imports
from django.conf import settings

# Module imports
from plane.db.models import DelayCase, Notification, User
from plane.utils import notification_policy

from . import roles

logger = logging.getLogger("plane.worker")


def app_url(path):
    base = (settings.APP_BASE_URL or settings.WEB_URL or "http://localhost:3000").rstrip("/")
    return f"{base}/{path.lstrip('/')}"


def case_url(case):
    slug = case.workspace.slug
    return app_url(f"{slug}/approvals?case={case.id}")


def _issue_data(case_or_change):
    issue = case_or_change.issue
    if issue is None:
        return None
    return {
        "id": str(issue.id),
        "name": issue.name,
        "identifier": issue.project.identifier if issue.project_id else "",
        "sequence_id": issue.sequence_id,
        "state_name": issue.state.name if issue.state_id else "",
        "state_group": issue.state.group if issue.state_id else "",
    }


def send(workspace, receiver_ids, text, *, actor=None, subject_of=None, url=None, case=None, heading=None):
    """One deadline notification to each receiver, on every channel the workspace policy allows."""
    receiver_ids = sorted({str(user_id) for user_id in receiver_ids if user_id} - ({str(actor.pk)} if actor else set()))
    if not receiver_ids:
        return 0
    try:
        policy = notification_policy.policy_for(workspace.id)
        category = notification_policy.DEADLINE
        issue = _issue_data(subject_of) if subject_of is not None else None
        url = url or app_url(f"{workspace.slug}/approvals")
        if policy["in_app"].get(category, True) and issue is not None:
            Notification.objects.bulk_create(
                [
                    Notification(
                        workspace=workspace,
                        project_id=subject_of.project_id,
                        receiver_id=receiver_id,
                        triggered_by=actor,
                        entity_identifier=issue["id"],
                        entity_name="issue",
                        title=text,
                        sender="deadline",
                        data={
                            "issue": issue,
                            "issue_activity": {
                                "id": str(case.id) if case else "",
                                "verb": "updated",
                                "field": "deadline",
                                "actor": str(actor.pk) if actor else "",
                                "new_value": text,
                                "old_value": "",
                            },
                            "deadline": {"case_id": str(case.id) if case else None, "url": url},
                        },
                    )
                    for receiver_id in receiver_ids
                ]
            )
        from plane.bgtasks.deadline_task import send_deadline_email, send_deadline_telegram

        subject = f"{issue['identifier']}-{issue['sequence_id']}: {text}" if issue else text
        for receiver_id in receiver_ids:
            if policy["email"].get(category, True):
                send_deadline_email.delay(receiver_id, subject, text, url)
            if policy["telegram"].get(category, True):
                if heading:
                    send_deadline_telegram.delay(receiver_id, subject, url, heading)
                else:
                    send_deadline_telegram.delay(receiver_id, subject, url)
        return len(receiver_ids)
    except Exception:  # noqa: BLE001 - never undo the decision that triggered it
        logger.exception("Deadline notification failed")
        return 0


def case_event(case, event, actor=None, recipients=None):
    """Tell the people a case event concerns."""
    case = DelayCase.objects.select_related("workspace", "issue", "issue__project", "issue__state").get(pk=case.pk)
    workspace = case.workspace
    who = roles.display_name(actor) if actor else ""
    item = case.issue_identifier
    url = case_url(case)
    developer = [str(case.developer_id)] if case.developer_id else []
    common = {"actor": actor, "subject_of": case, "url": url, "case": case}
    if event == "opened":
        leads = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)["team_lead"]
        send(workspace, developer, f"The deadline of {item} was missed: justify the delay", **common)
        send(workspace, leads, f"{case.developer_name} missed the deadline of {item}", **common)
    elif event == "submitted":
        send(
            workspace,
            case.current_approver_ids,
            f"{who} justified the delay on {item}: it waits for your approval",
            **common,
        )
    elif event == "approved":
        if case.status == "approved":
            send(workspace, developer, f"Your delay justification on {item} was approved", **common)
        else:
            send(
                workspace,
                case.current_approver_ids,
                f"A delay justification on {item} waits for your approval",
                **common,
            )
            send(workspace, developer, f"{who} approved your delay justification on {item}; it moved on", **common)
    elif event == "closed_by_date":
        others = [user_id for user_id in case.participant_ids or [] if user_id not in developer]
        send(workspace, developer, f"{who} set a new due date on {item}: no delay justification needed", **common)
        send(workspace, others, f"{who} set a new due date on {item}: its delay case is closed", **common)
    elif event == "returned":
        send(workspace, developer, f"{who} sent your delay justification on {item} back: please improve it", **common)
    elif event == "rejected":
        others = [user_id for user_id in case.participant_ids or [] if user_id not in developer]
        send(workspace, developer, f"{who} rejected your delay justification on {item}", **common)
        send(workspace, others, f"{who} rejected the delay justification on {item}", **common)
    elif event == "forwarded":
        send(workspace, case.current_approver_ids, f"{who} sent the delay case on {item} to you to decide", **common)
        send(workspace, developer, f"{who} sent your delay case on {item} to the CTO", **common)
    elif event == "escalated":
        send(
            workspace,
            recipients or [],
            f"Overdue step on {item}: the delay case of {case.developer_name} is past its time limit",
            **common,
        )
        # the people it waits on: still theirs to decide
        developer_turn = case.status == "awaiting_justification" and case.developer_id
        send(
            workspace,
            [str(case.developer_id)] if developer_turn else case.current_approver_ids or [],
            f"Reminder: the delay case on {item} is past its time limit and still waits for you",
            **common,
        )


def deadline_change_requested(change):
    """A due date change waits for approval: the requester's team leads (else the project's leads) are told."""
    try:
        change = (
            type(change)
            .objects.select_related("workspace", "issue", "issue__project", "issue__state")
            .get(pk=change.pk)
        )
        holders = roles.chain_holders(change.workspace_id, change.project_id, change.requested_by_id)
        receivers = holders["team_lead"]
        if not receivers and change.project_id:
            project = change.issue.project if change.issue else None
            receivers = (
                [str(user_id) for user_id in project.project_leads.values_list("id", flat=True)] if project else []
            )
        if not receivers:
            receivers = holders["director"]
        who = roles.display_name(change.requested_by)
        send(
            change.workspace,
            receivers,
            f"{who} moved the due date of {change.issue_identifier} to {change.target_date:%d %b %Y}: approve it"
            if change.target_date
            else f"{who} removed the due date of {change.issue_identifier}: approve it",
            actor=change.requested_by,
            subject_of=change,
            url=app_url(f"{change.workspace.slug}/approvals?tab=deadline_changes"),
        )
    except Exception:  # noqa: BLE001
        logger.exception("Deadline change notification failed")


def deadline_change_decided(change):
    try:
        change = (
            type(change)
            .objects.select_related("workspace", "issue", "issue__project", "issue__state")
            .get(pk=change.pk)
        )
        verb = "approved" if change.status == "approved" else "rejected"
        send(
            change.workspace,
            [change.requested_by_id],
            f"{roles.display_name(change.decided_by)} {verb} your due date change on {change.issue_identifier}",
            actor=change.decided_by,
            subject_of=change,
            url=app_url(f"{change.workspace.slug}/approvals?tab=deadline_changes"),
        )
    except Exception:  # noqa: BLE001
        logger.exception("Deadline change notification failed")


def daily_summary(workspace, stale_cases):
    """Directors and CTOs hear once a day about cases unresolved for over a week (one message each, not per case)."""
    if not stale_cases:
        return 0
    from plane.utils.directors import director_ids

    receivers = set(director_ids(workspace.id))
    for case in stale_cases:
        receivers |= set(roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)["cto"])
    count = len(stale_cases)
    text = f"{count} delay case{'s' if count != 1 else ''} unresolved for over a week"
    try:
        from plane.bgtasks.deadline_task import send_deadline_email, send_deadline_telegram

        policy = notification_policy.policy_for(workspace.id)
        url = app_url(f"{workspace.slug}/approvals?tab=all")
        for receiver_id in sorted(receivers):
            if policy["email"].get(notification_policy.DEADLINE, True):
                send_deadline_email.delay(receiver_id, text, text, url)
            if policy["telegram"].get(notification_policy.DEADLINE, True):
                send_deadline_telegram.delay(receiver_id, text, url)
    except Exception:  # noqa: BLE001
        logger.exception("Deadline summary failed")
    return len(receivers)


def user_email(user_id):
    return User.objects.filter(pk=user_id, is_active=True).values_list("email", flat=True).first()
