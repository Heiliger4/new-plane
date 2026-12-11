"""
Handing work over between teamspaces. Each state can belong to project teamspaces (none: everyone's), and its
assignees come from them. Moving a work item to a work state that some of its assignees aren't in starts a new
stretch of work, with its own assignees and due date:

- handed over: to another teamspace's state (people in a teamspace with "Moves work to other teamspaces" on, and
  admins). Its new due date applies as set.
- sent back: to a teamspace it was with before, for rework (a teamspace with "Sends work back" on, admins, or anyone
  when the workspace lets others send back). Its rework due date starts at today plus the workspace's rework time; a
  later one waits for approval (always, when sent by someone only the workspace setting allows), and that suggested
  date applies meanwhile.
- taken off hold: to a work state from an On hold one. A new due date is asked for: the old one plus the days on
  hold, or later with approval.

The app sends the move again with `handoff` ({"due_date", "note"}) and the new assignees once the person has filled
them in (the server's refusal, code HANDOFF_CODE, says what's needed). Closing, putting on hold, Backlog and Triage
never ask.
"""

# Python imports
from datetime import date, timedelta

# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import (
    DeadlineChangeStatus,
    GlobalTeamMember,
    IssueAssignee,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    StateGroup,
    WorkItemDeadline,
    WorkStretch,
    WorkStretchKind,
)

from . import roles
from .history import approved_deadline, identifier_of
from .on_hold import ON_HOLD_KEYS, hold_periods
from .settings import add_working_days, setting_for

HANDOFF_CODE = "handoff_required"
# moving into these asks for a new stretch; closing, holding, Backlog and Triage never do
WORK_GROUPS = (StateGroup.UNSTARTED.value, StateGroup.STARTED.value)
ADMIN = 20


def _is_hold(state):
    return bool(state and (state.group == StateGroup.ON_HOLD.value or state.system_key in ON_HOLD_KEYS))


def _as_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def state_team_ids(state):
    """The project teamspaces a state belongs to (empty: everyone's). On hold and Triage states are everyone's."""
    if state is None or _is_hold(state) or state.group == StateGroup.TRIAGE.value:
        return []
    return [
        str(team_id)
        for team_id in state.teams.filter(deleted_at__isnull=True, project_id=state.project_id).values_list(
            "id", flat=True
        )
    ]


def team_member_ids(team_ids):
    return {
        str(member_id)
        for member_id in ProjectTeamMember.objects.filter(
            team_id__in=team_ids, deleted_at__isnull=True, member__is_active=True
        ).values_list("member_id", flat=True)
    }


def state_member_ids(state):
    """Who may be assigned in this state: its teamspaces' people, or None when it is everyone's."""
    team_ids = state_team_ids(state)
    if not team_ids:
        return None
    return team_member_ids(team_ids)


def _people_team_ids(project_id, user_ids):
    """The project teamspaces these people are in."""
    return sorted(
        {
            str(team_id)
            for team_id in ProjectTeamMember.objects.filter(
                project_id=project_id, member_id__in=user_ids, deleted_at__isnull=True, team__deleted_at__isnull=True
            ).values_list("team_id", flat=True)
        }
    )


def _assignee_ids(issue):
    return sorted(
        str(user_id)
        for user_id in IssueAssignee.objects.filter(issue_id=issue.pk, deleted_at__isnull=True).values_list(
            "assignee_id", flat=True
        )
    )


def _requested_assignees(data):
    """The assignees the update sets (`assignee_ids` from the app, `assignees` from the public API), or None."""
    for key in ("assignee_ids", "assignees"):
        if key in (data or {}):
            return sorted({str(value) for value in (data.get(key) or []) if value})
    return None


def _new_state(data):
    for key in ("state_id", "state"):
        if (data or {}).get(key):
            return State.objects.filter(pk=data.get(key)).first()
    return None


def is_admin(user_id, workspace_id, project_id):
    return (
        roles.is_workspace_admin(workspace_id, user_id)
        or ProjectMember.objects.filter(project_id=project_id, member_id=user_id, role=ADMIN, is_active=True).exists()
    )


def _team_flag(user_id, workspace_id, flag):
    """Whether one of the person's teamspaces has this switch on."""
    return GlobalTeamMember.objects.filter(
        workspace_id=workspace_id,
        member_id=user_id,
        deleted_at__isnull=True,
        team__deleted_at__isnull=True,
        **{f"team__{flag}": True},
    ).exists()


def _earlier_team_ids(issue):
    """The teamspaces the work item was with before each hand-over so far."""
    seen = set()
    for team_ids in WorkStretch.objects.filter(issue_id=issue.pk).values_list("from_team_ids", flat=True):
        seen.update(str(team_id) for team_id in team_ids or [])
    return seen


def _held_days(issue):
    """Days of the hold it is in now."""
    periods = hold_periods(issue)
    if not periods:
        return 0
    start, _ = periods[-1]
    return max(0, (timezone.localdate() - timezone.localtime(start).date()).days)


def suggested_assignees(issue, team_ids, member_ids):
    """
    Who to start the window with: whoever had the work item before in these teamspaces (newest stretch first, e.g.
    the developer it goes back to), else the teamspaces' leads, else the only person in them.
    """
    if not member_ids:
        return []
    for row in (
        WorkStretch.objects.filter(issue_id=issue.pk)
        .order_by("-created_at")
        .values("assignee_ids", "previous_assignee_ids")
    ):
        for ids in (row["previous_assignee_ids"], row["assignee_ids"]):
            people = sorted({str(user_id) for user_id in ids or []} & member_ids)
            if people:
                return people
    leads = {
        str(user_id)
        for user_id in ProjectTeam.leads.through.objects.filter(projectteam_id__in=team_ids).values_list(
            "user_id", flat=True
        )
    } & member_ids
    if leads:
        return sorted(leads)
    return sorted(member_ids) if len(member_ids) == 1 else []


def rework_suggestion(workspace_id):
    setting = setting_for(workspace_id)
    return add_working_days(timezone.now(), setting.rework_days, setting.days_off).date()


def plan_move(user, issue, data):
    """
    What moving the work item with this update needs, or None when it is an ordinary move: {kind, state, team_ids,
    member_ids (None: anyone), needs_assignees, suggested_due_date, previous_due_date, refusal (why this person can't)}.
    """
    new_state = _new_state(data)
    old_state = issue.state if issue.state_id else None
    if new_state is None or old_state is None or new_state.pk == old_state.pk:
        return None
    if new_state.group not in WORK_GROUPS:
        return None
    member_ids = state_member_ids(new_state)
    current = _assignee_ids(issue)
    outside = member_ids is not None and any(user_id not in member_ids for user_id in current)
    if _is_hold(old_state):
        kind = WorkStretchKind.RESUME
    elif old_state.group in WORK_GROUPS and outside:
        team_ids = set(state_team_ids(new_state))
        kind = WorkStretchKind.SEND_BACK if team_ids & _earlier_team_ids(issue) else WorkStretchKind.HANDOFF
    else:
        return None

    previous_due = approved_deadline(issue)
    suggested = None
    if kind == WorkStretchKind.SEND_BACK:
        suggested = rework_suggestion(issue.workspace_id)
    elif kind == WorkStretchKind.RESUME and previous_due:
        suggested = max(previous_due + timedelta(days=_held_days(issue)), timezone.localdate())

    refusal = None
    forced_approval = False
    admin = is_admin(user.pk, issue.workspace_id, issue.project_id)
    if (
        kind == WorkStretchKind.HANDOFF
        and not admin
        and not _team_flag(user.pk, issue.workspace_id, "can_move_across_teams")
    ):
        refusal = "Only teamspaces that move work to other teamspaces can hand this work item over."
    if kind == WorkStretchKind.SEND_BACK and not admin and not _team_flag(user.pk, issue.workspace_id, "can_send_back"):
        if setting_for(issue.workspace_id).others_can_send_back:
            forced_approval = True
        else:
            refusal = "Only teamspaces that send work back can send this work item back."
    return {
        "kind": kind,
        "state": new_state,
        "old_state": old_state,
        "team_ids": state_team_ids(new_state),
        "member_ids": member_ids,
        "current_assignee_ids": current,
        "needs_assignees": outside,
        "suggested_due_date": suggested,
        "previous_due_date": previous_due,
        "forced_approval": forced_approval,
        "refusal": refusal,
    }


def _refusal_body(issue, plan, error):
    return {
        "error": error,
        "code": HANDOFF_CODE,
        "kind": plan["kind"],
        "state_id": str(plan["state"].pk),
        "team_ids": plan["team_ids"],
        "member_ids": sorted(plan["member_ids"]) if plan["member_ids"] is not None else None,
        "needs_assignees": plan["needs_assignees"],
        # who to start with (they can be changed)
        "suggested_assignee_ids": (
            suggested_assignees(issue, plan["team_ids"], plan["member_ids"]) if plan["needs_assignees"] else []
        ),
        "suggested_due_date": plan["suggested_due_date"].isoformat() if plan["suggested_due_date"] else None,
        "previous_due_date": plan["previous_due_date"].isoformat() if plan["previous_due_date"] else None,
        "needs_approval": plan["forced_approval"] and plan["kind"] != WorkStretchKind.SEND_BACK,
        # sent back: no dates here (the people reworking it set them)
        "needs_dates": plan["kind"] != WorkStretchKind.SEND_BACK,
    }


def check_move(user, issue, data):
    """
    (refusal Response, accepted plan) for the update: a refusal when the move needs a new stretch the update doesn't
    give (or the person can't make it), else the plan to record once the update is saved (None for an ordinary move).
    On acceptance the update's due date is set here (the date that applies now).
    """
    plan = plan_move(user, issue, data)
    if plan is None:
        # a move picked in the window that needs no new stretch: its due date is an ordinary change
        handoff = data.get("handoff") if isinstance(data.get("handoff"), dict) else None
        due = _as_date(handoff.get("due_date")) if handoff else None
        if due and "target_date" not in data:
            from plane.utils.permissions.work_items import work_item_update_denied

            # like any due date change: it needs the teamspace's edit permission (the deadline lock follows)
            denied = work_item_update_denied(
                user, issue.workspace.slug, issue.project_id, {"target_date": due.isoformat()}, issue_id=issue.pk
            )
            if denied:
                return denied, None
            data["target_date"] = due.isoformat()
        return None, None
    key = identifier_of(issue)
    if plan["refusal"]:
        return Response({"error": plan["refusal"]}, status=status.HTTP_403_FORBIDDEN), None
    handoff = data.get("handoff") if isinstance(data.get("handoff"), dict) else None
    if handoff is None:
        verb = {
            WorkStretchKind.HANDOFF: "is handed over",
            WorkStretchKind.SEND_BACK: "is sent back",
            WorkStretchKind.RESUME: "comes off hold",
        }[plan["kind"]]
        needs = "new assignees and a due date" if plan["needs_assignees"] else "a new due date"
        return Response(_refusal_body(issue, plan, f"{key} {verb}: it needs {needs}."), status=400), None

    # who works on it next: everyone in the new state's teamspaces
    assignees = _requested_assignees(data)
    final = assignees if assignees is not None else plan["current_assignee_ids"]
    if plan["member_ids"] is not None:
        if not final:
            return Response(_refusal_body(issue, plan, "Choose who works on it next."), status=400), None
        if any(user_id not in plan["member_ids"] for user_id in final):
            return (
                Response(_refusal_body(issue, plan, "Assignees must be in the state's teamspaces."), status=400),
                None,
            )

    if plan["kind"] == WorkStretchKind.SEND_BACK:
        # sent back: whoever reworks it sets its start and due date (until then it can't change state)
        data["start_date"] = None
        data["target_date"] = None
        plan.update(
            applied_due_date=None,
            requested_due_date=None,
            note=str(handoff.get("note") or "").strip()[:2000],
            assignee_ids=final,
        )
        return None, plan

    requested = _as_date(handoff.get("due_date"))
    if requested is None:
        return Response(_refusal_body(issue, plan, "Set the new due date."), status=400), None
    if requested < timezone.localdate():
        return Response(_refusal_body(issue, plan, "The due date can't be in the past."), status=400), None
    start = _as_date(data.get("start_date")) if "start_date" in data else _as_date(issue.start_date)
    if start and requested < start:
        return Response(_refusal_body(issue, plan, "The due date can't be before the start date."), status=400), None

    suggested = plan["suggested_due_date"]
    pending = None
    applied = requested
    if suggested and (requested > suggested or plan["forced_approval"]):
        # a later date (or any date from someone only the workspace setting lets send back) waits for approval
        applied = suggested
        pending = requested
    data["target_date"] = applied.isoformat()
    plan.update(
        applied_due_date=applied,
        requested_due_date=pending,
        note=str(handoff.get("note") or "").strip()[:2000],
        assignee_ids=final,
    )
    return None, plan


def record_move(user, issue, plan):
    """After the update is saved: the stretch, its due date as set (with the rank of who set it) and any request."""
    now = timezone.now()
    today = timezone.localdate()
    previous_due = plan["previous_due_date"]
    old_state = plan["old_state"]
    from_team_ids = state_team_ids(old_state) or _people_team_ids(issue.project_id, plan["current_assignee_ids"])
    kind_label = {"handoff": "handoff", "send_back": "rework", "resume": "resume"}[plan["kind"]]
    with transaction.atomic():
        WorkStretch.objects.create(
            workspace_id=issue.workspace_id,
            project_id=issue.project_id,
            issue_id=issue.pk,
            kind=plan["kind"],
            from_state=old_state,
            to_state=plan["state"],
            from_team_ids=from_team_ids,
            team_ids=plan["team_ids"],
            previous_assignee_ids=plan["current_assignee_ids"],
            assignee_ids=plan["assignee_ids"],
            previous_due_date=previous_due,
            due_date=plan["applied_due_date"],
            requested_due_date=plan["requested_due_date"],
            # a stretch ended from hold isn't judged here (its hold already kept it from being late)
            previous_on_time=(
                None if plan["kind"] == WorkStretchKind.RESUME or previous_due is None else today <= previous_due
            ),
            note=plan["note"],
            created_by=user,
        )
        level = roles.level_of(issue.workspace_id, issue.project_id, user.pk)
        common = {
            "workspace_id": issue.workspace_id,
            "project_id": issue.project_id,
            "issue_id": issue.pk,
            "issue_identifier": identifier_of(issue),
            "issue_name": issue.name[:512],
            "requested_by": user,
            "kind": kind_label,
        }
        if plan["kind"] == WorkStretchKind.SEND_BACK:
            # no due date until the people reworking it set one (at their own rank: nobody's lock stays on it)
            WorkItemDeadline.objects.create(
                **common,
                target_date=None,
                previous_date=previous_due,
                status=DeadlineChangeStatus.APPROVED,
                decided_by=user,
                decided_at=now,
                level=roles.LEVEL_MEMBER,
            )
            transaction.on_commit(lambda: _tell_sent_back(user, issue, plan))
            return
        # the due date in force from now (a new deadline: earlier holds no longer move it)
        WorkItemDeadline.objects.create(
            **common,
            target_date=plan["applied_due_date"],
            previous_date=previous_due,
            status=DeadlineChangeStatus.APPROVED,
            decided_by=user,
            decided_at=now,
            level=level,
        )
        # like any due date a director or above sets: the delay case of the stretch that ended has nothing left to
        # decide (left open, it would keep the next teamspace from moving or completing work that isn't late)
        from .cases import close_for_new_date

        close_for_new_date(issue.pk, user, level, plan["applied_due_date"])
        if plan["requested_due_date"]:
            WorkItemDeadline.objects.create(
                **common,
                target_date=plan["requested_due_date"],
                previous_date=plan["applied_due_date"],
                reason=plan["note"],
                status=DeadlineChangeStatus.PENDING,
                level=level,
            )


def date_setter_ids(issue, stretch=None):
    """
    Who sets the dates of work sent back: the leads of the teamspaces (in the state it went back to) its new
    assignees are in, else the leads of that state's teamspaces.
    """
    stretch = stretch or WorkStretch.objects.filter(issue_id=issue.pk).order_by("-created_at").first()
    if stretch is None or stretch.kind != WorkStretchKind.SEND_BACK:
        return set()
    state_teams = {str(team_id) for team_id in stretch.team_ids or []}
    their_teams = set(_people_team_ids(issue.project_id, stretch.assignee_ids or [])) & state_teams
    leads = {
        str(user_id)
        for user_id in ProjectTeam.leads.through.objects.filter(
            projectteam_id__in=their_teams or state_teams
        ).values_list("user_id", flat=True)
    }
    return leads


SENT_BACK_HEADING = "↩️  <b>Sent back</b>"


def _tell_sent_back(user, issue, plan):
    from .notify import app_url, send

    stretch = (
        WorkStretch.objects.filter(issue_id=issue.pk)
        .select_related("issue", "issue__project", "issue__state")
        .order_by("-created_at")
        .first()
    )
    key = identifier_of(issue)
    url = app_url(f"{issue.workspace.slug}/browse/{key}/")
    who = roles.display_name(user)
    leads = date_setter_ids(issue, stretch)
    send(
        issue.workspace,
        leads,
        f"{who} sent {key} back: set its start and due date",
        actor=user,
        subject_of=stretch,
        url=url,
        heading=SENT_BACK_HEADING,
    )
    send(
        issue.workspace,
        set(plan["assignee_ids"]) - leads,
        f"{who} sent {key} back to you; your team lead sets its dates",
        actor=user,
        subject_of=stretch,
        url=url,
        heading=SENT_BACK_HEADING,
    )


DATES_NEEDED = "It was sent back: its team lead sets the start and due date before its state changes."
LEAD_SETS_DATES = "It was sent back: only its team lead sets the start and due date."
DATE_FIELDS = ("start_date", "start_time", "target_date", "target_time")


def awaiting_dates(issue):
    """Sent back and its start or due date not set yet (by the people reworking it)."""
    if issue.start_date and issue.target_date:
        return False
    last = WorkStretch.objects.filter(issue_id=issue.pk).order_by("-created_at").values_list("kind", flat=True).first()
    return last == WorkStretchKind.SEND_BACK


def dates_needed_denied(user, issue, data):
    """
    The refusal for changing the state of a work item sent back without its dates, or None. The update may set them
    along with the move; admins still move it.
    """
    new_state = _new_state(data)
    if new_state is None or new_state.pk == issue.state_id or not awaiting_dates(issue):
        return None
    start = _as_date(data["start_date"]) if "start_date" in data else issue.start_date
    due = _as_date(data["target_date"]) if "target_date" in data else issue.target_date
    if start and due:
        return None
    if is_admin(user.pk, issue.workspace_id, issue.project_id):
        return None
    return Response({"error": DATES_NEEDED, "code": "dates_needed"}, status=status.HTTP_400_BAD_REQUEST)


def can_set_dates(user, issue):
    """Whether this person may set the dates of a work item sent back (its team lead, or an admin)."""
    return str(user.pk) in date_setter_ids(issue) or is_admin(user.pk, issue.workspace_id, issue.project_id)


def lead_dates_exempt(user, issue_id, data):
    """
    The update minus its dates when the team lead sets the dates of a work item sent back: theirs to set whatever
    their teamspace's edit permission (it's checked on the rest of the update).
    """
    if not any(field in (data or {}) for field in DATE_FIELDS):
        return data
    from plane.db.models import Issue

    issue = Issue.objects.filter(pk=issue_id).first()
    if issue is None or not awaiting_dates(issue) or str(user.pk) not in date_setter_ids(issue):
        return data
    return {key: value for key, value in data.items() if key not in DATE_FIELDS}


def dates_edit_denied(user, issue, data):
    """The refusal for anyone but the team lead (or an admin) setting the dates of a work item sent back, or None."""
    if not any(field in (data or {}) for field in DATE_FIELDS) or not awaiting_dates(issue):
        return None
    if can_set_dates(user, issue):
        return None
    return Response({"error": LEAD_SETS_DATES, "code": "lead_sets_dates"}, status=status.HTTP_403_FORBIDDEN)


def assignee_limit_denied(issue, data, user=None):
    """
    The refusal for assigning someone outside the teamspaces of the state the work item is in (or moves to), or None.
    People already assigned stay (they may have left the teamspace since); only new picks are limited.
    """
    assignees = _requested_assignees(data)
    if not assignees or (user is not None and roles.is_super_admin(user.pk)):
        return None
    state = _new_state(data) or (issue.state if issue.state_id else None)
    member_ids = state_member_ids(state)
    if member_ids is None:
        return None
    current = set(_assignee_ids(issue))
    added = [user_id for user_id in assignees if user_id not in current]
    if all(user_id in member_ids for user_id in added):
        return None
    return Response(
        {"error": f"In {state.name}, only people in its teamspaces can be assigned.", "code": "assignee_outside_state"},
        status=status.HTTP_400_BAD_REQUEST,
    )


def send_back_target(user, issue):
    """
    Where this person can send the work item back to (the state its last hand-over came from), as {id, name}, or
    None: nothing was handed over, it has moved on since, or they may not send it back.
    """
    if not issue.state_id:
        return None
    last = (
        WorkStretch.objects.filter(issue_id=issue.pk)
        .exclude(kind=WorkStretchKind.RESUME)
        .select_related("from_state")
        .order_by("-created_at")
        .first()
    )
    state = last.from_state if last else None
    if state is None or state.deleted_at is not None or state.pk == issue.state_id:
        return None
    plan = plan_move(user, issue, {"state_id": str(state.pk)})
    if plan is None or plan["kind"] != WorkStretchKind.SEND_BACK or plan["refusal"]:
        return None
    return {"id": str(state.pk), "name": state.name}


def stretch_summary(issue):
    """The work item's stretches so far, for its deadline panel."""
    rows = list(
        WorkStretch.objects.filter(issue_id=issue.pk)
        .select_related("from_state", "to_state", "created_by")
        .order_by("created_at")
    )
    team_names = dict(
        ProjectTeam.objects.filter(
            pk__in={team_id for row in rows for team_id in (row.team_ids or []) + (row.from_team_ids or [])}
        ).values_list("id", "name")
    )
    team_names = {str(key): value for key, value in team_names.items()}
    return {
        "sent_back": sum(1 for row in rows if row.kind == WorkStretchKind.SEND_BACK),
        "stretches": [
            {
                "id": str(row.id),
                "kind": row.kind,
                "at": row.created_at,
                "by": roles.display_name(row.created_by),
                "from_state": row.from_state.name if row.from_state else "",
                "to_state": row.to_state.name if row.to_state else "",
                "teams": [team_names.get(str(team_id), "") for team_id in row.team_ids or []],
                "due_date": row.due_date,
                "requested_due_date": row.requested_due_date,
                "previous_due_date": row.previous_due_date,
                "previous_on_time": row.previous_on_time,
                "note": row.note,
            }
            for row in rows
        ],
    }


def sent_back_counts(issue_ids):
    """{issue id: times sent back} for these work items."""
    counts = {}
    for issue_id in WorkStretch.objects.filter(issue_id__in=issue_ids, kind=WorkStretchKind.SEND_BACK).values_list(
        "issue_id", flat=True
    ):
        counts[str(issue_id)] = counts.get(str(issue_id), 0) + 1
    return counts
