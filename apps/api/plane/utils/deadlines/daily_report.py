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

It also lists every work item still overdue (due before that day, not done, not on hold; time on hold moves the due
date), with how many days late, to the same people. Each work item names its team lead.

Team leads and directors also get an "Idle people" alert (its own row in the policy) at the workspace's idle alert
time (Deadline approvals settings): the workspace Members of their teamspaces who became idle since the last one, that
is who are in a project but have no open work assigned to them (work on hold still counts as work).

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
    IssueAssignee,
    ProjectMember,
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


def overdue_before(workspace_id, day):
    """Work items whose due date, moved on by their time on hold, is before `day` and that are still open."""
    from .history import overdue

    candidates = (
        Issue.issue_objects.filter(workspace_id=workspace_id, target_date__lt=day)
        .exclude(state__group__in=CLOSED_GROUPS)
        .exclude(state__system_key__in=ON_HOLD_KEYS)
        .exclude(project__status="on_hold")
        .filter(project__archived_at__isnull=True)
        .select_related("project", "state")
        .order_by("target_date", "project__identifier", "sequence_id")
    )
    return [issue for issue in candidates if overdue(issue, today=day)]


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
    """
    {user id: [(issue, owner names, whether it is theirs, team lead names)]} for a list of work items, one row per
    work item.
    """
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
        lead_ids = set()
        for owner in owners:
            holders = roles.chain_holders(workspace_id, issue.project_id, owner)
            lead_ids.update(str(user_id) for user_id in holders["team_lead"] if str(user_id) not in owners)
            for step_ids in holders.values():
                for user_id in step_ids:
                    concerned.setdefault(str(user_id), False)
        leads = sorted(roles.display_name(user) for user in User.objects.filter(id__in=lead_ids))
        # the usual report, for those who still get it
        concerned = {user_id: mine for user_id, mine in concerned.items() if user_id not in without_own}
        # the teamspaces' reports admins send further
        issue_teams = set().union(*(teams_of[owner] for owner in owners)) if owners else set()
        for user_id, teams in subscribed.items():
            if user_id in active and (teams is None or teams & issue_teams):
                concerned.setdefault(user_id, user_id in owners)
        for user_id, mine in concerned.items():
            report[user_id].append((issue, names, mine, leads))
    return report


def idle_people(workspace):
    """{user id: [project ids]} for workspace Members who are in a project but have no open work assigned to them."""
    from plane.utils.executive_dashboard import workspace_role_member_ids

    members = {str(i) for i in workspace_role_member_ids(workspace)}
    if not members:
        return {}
    projects = defaultdict(list)
    for member_id, project_id in ProjectMember.objects.filter(
        workspace_id=workspace.id,
        member_id__in=members,
        is_active=True,
        deleted_at__isnull=True,
        project__archived_at__isnull=True,
        project__deleted_at__isnull=True,
    ).values_list("member_id", "project_id"):
        projects[str(member_id)].append(project_id)
    busy = {
        str(i)
        for i in IssueAssignee.objects.filter(
            workspace_id=workspace.id,
            assignee_id__in=list(projects),
            deleted_at__isnull=True,
            issue__deleted_at__isnull=True,
            issue__archived_at__isnull=True,
            issue__is_draft=False,
        )
        .exclude(issue__state__group__in=CLOSED_GROUPS)
        .values_list("assignee_id", flat=True)
    }
    return {member_id: project_ids for member_id, project_ids in projects.items() if member_id not in busy}


def idle_recipients(workspace, idle=None):
    """{receiver id: [idle person]} for the leads and directors of each idle person's teamspaces (not the person)."""
    idle = idle_people(workspace) if idle is None else idle
    if not idle:
        return {}
    users = {str(u.id): u for u in User.objects.filter(id__in=list(idle))}
    report = defaultdict(dict)
    for member_id, project_ids in idle.items():
        person = users.get(member_id)
        if person is None:
            continue
        row = {
            "member_id": member_id,
            "name": roles.display_name(person),
            "url": app_url(f"{workspace.slug}/profile/{member_id}/"),
        }
        for project_id in project_ids:
            # only their own teamspaces' leads and directors (no workspace-wide fallback)
            for user_id in roles.teamspace_leads_and_directors(workspace.id, project_id, member_id):
                if str(user_id) != member_id:
                    report[str(user_id)][member_id] = row
    return {receiver: sorted(rows.values(), key=lambda r: r["name"].lower()) for receiver, rows in report.items()}


def _item(workspace, issue, names, mine, leads, day=None):
    key = f"{issue.project.identifier}-{issue.sequence_id}"
    due = issue.target_date
    return {
        "id": str(issue.id),
        "project_id": str(issue.project_id),
        "identifier": issue.project.identifier,
        "sequence_id": issue.sequence_id,
        "key": key,
        "name": issue.name,
        "owners": names,
        "mine": mine,
        "team_leads": leads,
        "due": due.isoformat() if due else None,
        # overdue items: how many days past the due date
        "days_late": (day - due).days if day and due else 0,
        "url": app_url(f"{workspace.slug}/browse/{key}/"),
    }


def title_for(count, day, idle_count=0, overdue_count=0):
    """The subject: the day, then what is in it, like "Deadlines report · 05 Dec 2026 · 2 missed today · 9 overdue"."""
    parts = []
    if count:
        parts.append(f"{count} missed today")
    if overdue_count:
        parts.append(f"{overdue_count} overdue")
    if idle_count:
        parts.append(f"{idle_count} idle")
    return " · ".join([f"Deadlines report · {day:%d %b %Y}", *parts])


def send_report(workspace, day, issues=None):
    """Send `day`'s report in a workspace. Returns how many people it went to."""
    reached = set()
    policy = notification_policy.policy_for(workspace.id)
    category = notification_policy.DEADLINE_REPORT
    channels = [channel for channel in notification_policy.CHANNELS if policy[channel].get(category, True)]
    if not channels:
        return len(reached)
    issues = list(issues if issues is not None else missed_on(workspace.id, day))
    late = overdue_before(workspace.id, day)
    if not issues and not late:
        return len(reached)
    from plane.bgtasks.deadline_task import send_deadline_report_email, send_deadline_report_telegram

    url = app_url(f"{workspace.slug}/notifications")
    missed = recipients(workspace.id, issues) if issues else {}
    overdue_by_receiver = recipients(workspace.id, late) if late else {}
    for receiver_id in sorted(set(missed) | set(overdue_by_receiver)):
        rows = missed.get(receiver_id, [])
        # their own first, then their people's
        rows.sort(key=lambda row: (not row[2], row[0].project.identifier, row[0].sequence_id))
        items = [_item(workspace, *row) for row in rows]
        # the longest overdue first
        late_rows = sorted(overdue_by_receiver.get(receiver_id, []), key=lambda row: row[0].target_date)
        late_items = [_item(workspace, *row, day=day) for row in late_rows]
        title = title_for(len(items), day, overdue_count=len(late_items))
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
                            # every work item still past its due date, with its team lead
                            "overdue": late_items[:MAX_ITEMS],
                            "overdue_count": len(late_items),
                        }
                    },
                )
            if "email" in channels:
                send_deadline_report_email.delay(
                    receiver_id,
                    title,
                    items[:MAX_ITEMS],
                    len(items),
                    url,
                    overdue=late_items[:MAX_ITEMS],
                    overdue_count=len(late_items),
                )
            if "telegram" in channels:
                send_deadline_report_telegram.delay(
                    receiver_id,
                    title,
                    items[:MAX_ITEMS],
                    len(items),
                    url,
                    overdue=late_items[:MAX_ITEMS],
                    overdue_count=len(late_items),
                )
            reached.add(receiver_id)
        except Exception:  # noqa: BLE001 - one person's report can't stop everyone else's
            logger.exception("Deadline report for %s not sent", receiver_id)
    return len(reached)


def send_idle_people(workspace, day, idle=None):
    """
    Each team lead's and director's list of their teamspaces' idle people (`idle`: {member id: [project ids]}, all of
    them when None), on the channels the "Idle people" row of the policy allows. Returns the ids it went to.
    """
    policy = notification_policy.policy_for(workspace.id)
    category = notification_policy.IDLE_PEOPLE
    channels = [channel for channel in notification_policy.CHANNELS if policy[channel].get(category, True)]
    if not channels:
        return []
    idle_by_receiver = idle_recipients(workspace, idle)
    if not idle_by_receiver:
        return []
    from plane.bgtasks.deadline_task import send_idle_people_email, send_idle_people_telegram

    url = app_url(f"{workspace.slug}/notifications")
    reached = []
    for receiver_id in sorted(idle_by_receiver):
        people = idle_by_receiver[receiver_id]
        title = f"Became idle · {day:%d %b %Y} · {len(people)}"
        try:
            if "in_app" in channels:
                Notification.objects.create(
                    workspace=workspace,
                    project=None,
                    receiver_id=receiver_id,
                    entity_identifier=None,
                    entity_name="idle_people",
                    title=title,
                    sender="deadline",
                    data={"idle_people": {"date": day.isoformat(), "people": people[:MAX_ITEMS], "count": len(people)}},
                )
            if "email" in channels:
                send_idle_people_email.delay(receiver_id, title, people[:MAX_ITEMS], url)
            if "telegram" in channels:
                send_idle_people_telegram.delay(receiver_id, title, people[:MAX_ITEMS], url)
            reached.append(receiver_id)
        except Exception:  # noqa: BLE001 - one person's alert can't stop everyone else's
            logger.exception("Idle people alert for %s not sent", receiver_id)
    return reached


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


def send_due_idle_alerts(now=None):
    """
    The per-minute run: in each workspace whose day reached its idle alert time and didn't have the alert yet, team
    leads and directors hear who in their teamspaces became idle since the last one (people still idle aren't listed
    again; someone who gets work and later runs out of it again is).
    """
    results = {}
    for setting in WorkspaceDeadlineSetting.objects.select_related("workspace").filter(
        workspace__deleted_at__isnull=True
    ):
        workspace = setting.workspace
        local = local_now(workspace, now)
        if local.time() < setting.idle_alert_time:
            continue
        day = local.date()
        try:
            claimed = (
                WorkspaceDeadlineSetting.objects.filter(pk=setting.pk)
                .filter(Q(idle_alert_sent_on__isnull=True) | Q(idle_alert_sent_on__lt=day))
                .update(idle_alert_sent_on=day)
            )
            if not claimed:
                continue
            idle = idle_people(workspace)
            already = set(setting.idle_alerted_ids or [])
            new = {member_id: projects for member_id, projects in idle.items() if member_id not in already}
            WorkspaceDeadlineSetting.objects.filter(pk=setting.pk).update(idle_alerted_ids=sorted(idle))
            if new:
                results[workspace.slug] = len(send_idle_people(workspace, day, new))
        except Exception:  # noqa: BLE001 - one workspace can't stop the others
            logger.exception("Idle people alert for workspace %s failed", workspace.slug)
    return results
