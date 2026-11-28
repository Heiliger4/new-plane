"""
The evening report of the day's missed deadlines: at the end of each workspace's day, everyone concerned gets ONE
notification listing the work items whose due date was that day and that are still not done, in the app, by email
and on Telegram: its own row in the workspace's notification policy ("Daily missed-deadline report", Workspace
settings, Notifications), on in every channel unless admins turn one off.

Who hears about a work item: its assignees, and their team leads, directors and the project's CTOs; for a work item
nobody is assigned to, its creator (and theirs). Admins can also send it further (and still each person gets one
report a day):
- a teamspace with "Daily missed-deadline report" on (Settings, Teamspaces, its permissions): everyone in it gets the
  work items its people missed;
- a person's "Daily report" chip (Settings, Notifications): their own report on or off, plus every teamspace's work
  items or chosen teamspaces' (`DeadlineReportRecipient`).
A work item belongs to the teamspaces of its assignees, or its creator's when nobody is assigned.

The hourly beat task calls `send_due_reports`; a workspace's report goes out on the first run from REPORT_HOUR in its
time zone, once a day (`WorkspaceDeadlineSetting.report_sent_on`), so a worker that was down at that hour catches up
later the same evening.
"""

# Python imports
import logging
from collections import defaultdict
from zoneinfo import ZoneInfo

# Django imports
from django.db.models import Q
from django.utils import timezone

# Module imports
from plane.db.models import (
    DeadlineReportRecipient,
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    Notification,
    User,
    Workspace,
    WorkspaceDeadlineSetting,
    WorkspaceMember,
)
from plane.utils import notification_policy

from . import roles
from .detection import CLOSED_GROUPS, ON_HOLD_KEYS
from .notify import app_url
from .settings import setting_for

logger = logging.getLogger("plane.worker")

# the end of the working day, in the workspace's time zone
REPORT_HOUR = 18
# what one notification lists at most (the count is always the full one)
MAX_ITEMS = 50
DEFAULT_TIMEZONE = "Africa/Addis_Ababa"


def local_now(workspace, now=None):
    now = now or timezone.now()
    try:
        zone = ZoneInfo(workspace.timezone or DEFAULT_TIMEZONE)
    except Exception:  # noqa: BLE001 - an unknown zone name falls back to the default
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    return now.astimezone(zone)


def missed_on(workspace_id, day):
    """Work items due on `day` that aren't done or cancelled, nor waiting in an On hold state or an on-hold project."""
    return (
        Issue.issue_objects.filter(workspace_id=workspace_id, target_date=day)
        .exclude(state__group__in=CLOSED_GROUPS)
        .exclude(state__system_key__in=ON_HOLD_KEYS)
        .exclude(project__status="on_hold")
        .filter(project__archived_at__isnull=True)
        .select_related("project")
        .order_by("project__identifier", "sequence_id")
    )


def _members(workspace_id, user_ids):
    return {
        str(user_id)
        for user_id in WorkspaceMember.objects.filter(
            workspace_id=workspace_id,
            member_id__in=user_ids,
            is_active=True,
            member__is_active=True,
            member__is_bot=False,
        ).values_list("member_id", flat=True)
    }


def owners_of(workspace_id, issue):
    """Who answers for a work item: its assignees, or its creator when nobody is assigned (user ids as strings)."""
    assignee_ids = list(
        User.objects.filter(issue_assignee__issue=issue, issue_assignee__deleted_at__isnull=True).values_list(
            "id", flat=True
        )
    )
    owners = _members(workspace_id, assignee_ids)
    if not owners and issue.created_by_id:
        owners = _members(workspace_id, [issue.created_by_id])
    return owners


def _extra_recipients(workspace_id):
    """
    Who admins send reports to beyond the usual: ({team id: its people}, {user id: team ids whose report they get or
    None for every one}, user ids who don't get the usual report).
    """
    team_people = defaultdict(set)
    for team_id, member_id in GlobalTeamMember.objects.filter(workspace_id=workspace_id).values_list(
        "team_id", "member_id"
    ):
        team_people[team_id].add(str(member_id))
    subscribed = {}
    for team_id in GlobalTeam.objects.filter(workspace_id=workspace_id, daily_report=True).values_list("id", flat=True):
        for user_id in team_people[team_id]:
            if subscribed.get(user_id, set()) is not None:
                subscribed.setdefault(user_id, set()).add(team_id)
    without_own = set()
    for row in DeadlineReportRecipient.objects.filter(workspace_id=workspace_id).prefetch_related("teamspaces"):
        user_id = str(row.member_id)
        if not row.own:
            without_own.add(user_id)
        if row.all_teamspaces:
            subscribed[user_id] = None
        elif subscribed.get(user_id, set()) is not None:
            teams = {team.id for team in row.teamspaces.all()}
            if teams:
                subscribed.setdefault(user_id, set()).update(teams)
    return team_people, subscribed, without_own


def recipients(workspace_id, issues):
    """{user id: [(issue, owner names, whether it is theirs)]} for a day's missed work items, one row per work item."""
    team_people, subscribed, without_own = _extra_recipients(workspace_id)
    active = _members(workspace_id, list(subscribed))
    teams_of = defaultdict(set)
    for team_id, people in team_people.items():
        for user_id in people:
            teams_of[user_id].add(team_id)
    report = defaultdict(list)
    for issue in issues:
        owners = owners_of(workspace_id, issue)
        names = sorted(roles.display_name(user) for user in User.objects.filter(id__in=owners))
        concerned = {owner: True for owner in owners}
        for owner in owners:
            for step_ids in roles.chain_holders(workspace_id, issue.project_id, owner).values():
                for user_id in step_ids:
                    concerned.setdefault(str(user_id), False)
        # the usual report, for those who still get it
        concerned = {user_id: mine for user_id, mine in concerned.items() if user_id not in without_own}
        # the teamspaces' reports admins send further
        issue_teams = set().union(*(teams_of[owner] for owner in owners)) if owners else set()
        for user_id, teams in subscribed.items():
            if user_id in active and (teams is None or teams & issue_teams):
                concerned.setdefault(user_id, user_id in owners)
        for user_id, mine in concerned.items():
            report[user_id].append((issue, names, mine))
    return report


def _item(workspace, issue, names, mine):
    key = f"{issue.project.identifier}-{issue.sequence_id}"
    return {
        "id": str(issue.id),
        "project_id": str(issue.project_id),
        "identifier": issue.project.identifier,
        "sequence_id": issue.sequence_id,
        "key": key,
        "name": issue.name,
        "owners": names,
        "mine": mine,
        "url": app_url(f"{workspace.slug}/browse/{key}/"),
    }


def title_for(count, day):
    items = "work item" if count == 1 else "work items"
    return f"Daily report: {count} {items} missed {'its' if count == 1 else 'their'} deadline today ({day:%d %b %Y})"


def send_report(workspace, day, issues=None):
    """Send `day`'s report in a workspace. Returns how many people it went to."""
    policy = notification_policy.policy_for(workspace.id)
    category = notification_policy.DEADLINE_REPORT
    channels = [channel for channel in notification_policy.CHANNELS if policy[channel].get(category, True)]
    if not channels:
        return 0
    issues = list(issues if issues is not None else missed_on(workspace.id, day))
    if not issues:
        return 0
    from plane.bgtasks.deadline_task import send_deadline_report_email, send_deadline_report_telegram

    url = app_url(f"{workspace.slug}/notifications")
    sent = 0
    for receiver_id, rows in sorted(recipients(workspace.id, issues).items()):
        # their own first, then their people's
        rows.sort(key=lambda row: (not row[2], row[0].project.identifier, row[0].sequence_id))
        items = [_item(workspace, issue, names, mine) for issue, names, mine in rows]
        title = title_for(len(items), day)
        try:
            if "in_app" in channels:
                Notification.objects.create(
                    workspace=workspace,
                    project=None,
                    receiver_id=receiver_id,
                    entity_identifier=None,
                    entity_name="deadline_report",
                    title=title,
                    sender="deadline",
                    data={
                        "deadline_report": {
                            "date": day.isoformat(),
                            "count": len(items),
                            "items": items[:MAX_ITEMS],
                        }
                    },
                )
            if "email" in channels:
                send_deadline_report_email.delay(receiver_id, title, items[:MAX_ITEMS], len(items), url)
            if "telegram" in channels:
                send_deadline_report_telegram.delay(receiver_id, title, items[:MAX_ITEMS], len(items), url)
            sent += 1
        except Exception:  # noqa: BLE001 - one person's report can't stop everyone else's
            logger.exception("Deadline report for %s not sent", receiver_id)
    return sent


def _claim(workspace, day):
    """Whether this run sends `day`'s report (nobody did yet): marks it sent first, so it goes out once."""
    setting = setting_for(workspace.id)
    return bool(
        WorkspaceDeadlineSetting.objects.filter(pk=setting.pk)
        .filter(Q(report_sent_on__isnull=True) | Q(report_sent_on__lt=day))
        .update(report_sent_on=day)
    )


def send_due_reports(now=None):
    """The hourly run: the report of every workspace whose day reached REPORT_HOUR and didn't have it yet."""
    results = {}
    for workspace in Workspace.objects.all():
        local = local_now(workspace, now)
        if local.hour < REPORT_HOUR:
            continue
        try:
            if _claim(workspace, local.date()):
                results[workspace.slug] = send_report(workspace, local.date())
        except Exception:  # noqa: BLE001 - one workspace can't stop the others
            logger.exception("Deadline report for workspace %s failed", workspace.slug)
    return results
