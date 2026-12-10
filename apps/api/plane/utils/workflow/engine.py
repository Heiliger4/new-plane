"""
What the workflow does to work items:

- add_steps: give a feature one sub-work item per step and team, assigned to the team's lead. Steps that come after
  nothing start in the first unstarted state (Todo); the rest wait in Backlog.
- on_state_changed: when a step's item is done, every waiting step whose earlier steps are all done moves to Todo.
  The feature follows its steps: In Progress once work starts, Done when every step is done.
- send_back: reopen an earlier step's item (In Progress, same assignees, rework count + 1), with a reason as a comment
  and optionally a bug; the sender and every step after the reopened one wait in Backlog again.
"""

# Python imports
import json
import threading
from collections import defaultdict
from contextlib import contextmanager

# Django imports
from django.db import transaction
from django.utils import timezone
from django.utils.html import escape

# Module imports
from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    IssueRelation,
    Label,
    State,
    WorkflowStep,
    WorkflowStepItem,
)
from plane.db.models.state import StateGroup
from plane.utils.exception_logger import log_exception

BACKLOG = StateGroup.BACKLOG.value
UNSTARTED = StateGroup.UNSTARTED.value
STARTED = StateGroup.STARTED.value
COMPLETED = StateGroup.COMPLETED.value
CANCELLED = StateGroup.CANCELLED.value
FINISHED = (COMPLETED, CANCELLED)

_local = threading.local()


class WorkflowError(Exception):
    pass


@contextmanager
def _busy():
    """While the workflow moves items itself, their saves don't trigger it again."""
    before = getattr(_local, "busy", False)
    _local.busy = True
    try:
        yield
    finally:
        _local.busy = before


def _log(kind, issue, actor_id, requested, current=None):
    data = dict(
        type=kind,
        requested_data=json.dumps(requested) if requested is not None else None,
        current_instance=json.dumps(current) if current is not None else None,
        issue_id=str(issue.id),
        project_id=str(issue.project_id),
        actor_id=str(actor_id) if actor_id else None,
        epoch=int(timezone.now().timestamp()),
        notification=True,
    )

    def send():
        from plane.bgtasks.issue_activities_task import issue_activity

        try:
            issue_activity.delay(**data)
        except Exception as e:
            log_exception(e)

    transaction.on_commit(send)


def state_for(project_id, group):
    states = State.objects.filter(project_id=project_id, group=group, is_triage=False)
    if group == BACKLOG:
        return states.order_by("-default", "sequence").first() or state_for(project_id, UNSTARTED)
    return states.order_by("sequence").first()


def _move(issue, group, actor_id):
    state = state_for(issue.project_id, group)
    if not state or issue.state_id == state.id:
        return False
    old = issue.state_id
    issue.state = state
    issue.save()
    _log("issue.activity.updated", issue, actor_id, {"state_id": str(state.id)}, {"state_id": str(old)})
    return True


def active_steps(project_id):
    return list(WorkflowStep.objects.filter(project_id=project_id).prefetch_related("teams", "after", "send_back_to"))


def active_items(feature_id):
    return list(
        WorkflowStepItem.objects.filter(
            feature_id=feature_id,
            step__deleted_at__isnull=True,
            issue__deleted_at__isnull=True,
            issue__archived_at__isnull=True,
        ).select_related("issue", "issue__state", "step", "team")
    )


def _by_step(items):
    grouped = defaultdict(list)
    for item in items:
        grouped[item.step_id].append(item)
    return grouped


def _group(item):
    return item.issue.state.group if item.issue.state_id else BACKLOG


def _step_done(items):
    return all(_group(item) in FINISHED for item in items)


def _team_lead_id(team):
    if not team:
        return None
    if team.lead_id:
        return team.lead_id
    first = team.leads.order_by("id").first()
    return first.id if first else None


# how far up the parents are followed (a guard against a parent loop)
MAX_DEPTH = 50


def within_a_step(issue):
    """Whether the work item is a step of a feature, or a sub-work item (at any depth) of one: it can't have steps."""
    chain, seen, current = [], set(), issue.id
    while current and current not in seen and len(chain) < MAX_DEPTH:
        seen.add(current)
        chain.append(current)
        current = Issue.all_objects.filter(pk=current).values_list("parent_id", flat=True).first()
    return WorkflowStepItem.objects.filter(issue_id__in=chain, step__deleted_at__isnull=True).exists()


def add_steps(feature, actor_id):
    """Create the feature's step items. Returns them."""
    if within_a_step(feature):
        raise WorkflowError("This work item is part of a step, so it can't have steps.")
    if active_items(feature.id):
        raise WorkflowError("This feature already has its steps.")
    steps = active_steps(feature.project_id)
    if not steps:
        raise WorkflowError("Set the steps first in Settings › Workflows.")

    created = []
    with transaction.atomic(), _busy():
        for step in steps:
            teams = [team for team in step.teams.all() if team.deleted_at is None] or [None]
            group = UNSTARTED if not step.after.exists() else BACKLOG
            state = state_for(feature.project_id, group)
            for team in teams:
                label = f"{step.name} ({team.name})" if team and len(teams) > 1 else step.name
                issue = Issue.objects.create(
                    project_id=feature.project_id,
                    workspace_id=feature.workspace_id,
                    name=f"{label} · {feature.name}"[:255],
                    parent=feature,
                    state=state,
                    priority=feature.priority,
                )
                lead_id = _team_lead_id(team)
                if lead_id:
                    IssueAssignee.objects.create(issue=issue, assignee_id=lead_id, project_id=feature.project_id)
                created.append(
                    WorkflowStepItem.objects.create(
                        project_id=feature.project_id, feature=feature, step=step, issue=issue, team=team
                    )
                )
                _log("issue.activity.created", issue, actor_id, {"name": issue.name})
    return created


def start_ready_steps(feature_id, actor_id):
    """Move every waiting step whose earlier steps are all done to Todo."""
    items = active_items(feature_id)
    grouped = _by_step(items)
    started = []
    for step in {item.step_id: item.step for item in items}.values():
        mine = grouped[step.id]
        if not all(_group(item) == BACKLOG for item in mine):
            continue
        earlier = [other.id for other in step.after.all() if other.deleted_at is None]
        if all(_step_done(grouped.get(other_id, [])) for other_id in earlier):
            for item in mine:
                if _move(item.issue, UNSTARTED, actor_id):
                    started.append(item)
    return started


def sync_feature(feature_id, actor_id):
    """The feature is In Progress once a step starts and Done when every step is done."""
    items = active_items(feature_id)
    if not items:
        return
    feature = Issue.objects.filter(pk=feature_id).select_related("state").first()
    if not feature or not feature.state_id:
        return
    groups = [_group(item) for item in items]
    current = feature.state.group
    if all(group in FINISHED for group in groups) and COMPLETED in groups:
        if current != COMPLETED:
            _move(feature, COMPLETED, actor_id)
    elif any(group in (STARTED, COMPLETED) for group in groups) and current in (BACKLOG, UNSTARTED, COMPLETED):
        _move(feature, STARTED, actor_id)


def on_state_changed(issue):
    """Called after any work item's state changes."""
    if getattr(_local, "busy", False):
        return
    item = (
        WorkflowStepItem.objects.filter(issue_id=issue.id, step__deleted_at__isnull=True)
        .select_related("project")
        .first()
    )
    if not item or not item.project.workflow_view:
        return
    actor_id = issue.updated_by_id
    with _busy():
        if issue.state and issue.state.group in FINISHED:
            start_ready_steps(item.feature_id, actor_id)
        sync_feature(item.feature_id, actor_id)


def _downstream(step_ids, steps):
    """The steps that come after these, directly or through others."""
    after = {step.id: {other.id for other in step.after.all()} for step in steps}
    found = set()
    frontier = set(step_ids)
    while frontier:
        nxt = {step_id for step_id, earlier in after.items() if earlier & frontier and step_id not in found}
        found |= nxt
        frontier = nxt
    return found


def _bug_label(project_id, workspace_id):
    from plane.utils.performance.scoring import get_bug_label_names

    for name in get_bug_label_names(workspace_id):
        label = Label.objects.filter(project_id=project_id, name__iexact=name).first()
        if label:
            return label
    return None


def send_back(item, target_issue_ids, reason, actor_id, bug_id=None, bug_name=None):
    """Reopen earlier steps' items. Returns (reopened items, bug or None)."""
    reason = (reason or "").strip()
    if not reason:
        raise WorkflowError("Say why it's sent back.")
    allowed = {step.id for step in item.step.send_back_to.all() if step.deleted_at is None}
    if not allowed:
        raise WorkflowError(f"{item.step.name} can't send work back.")
    wanted = {str(issue_id) for issue_id in target_issue_ids or []}
    if not wanted:
        raise WorkflowError("Pick what to send it back to.")
    items = active_items(item.feature_id)
    targets = [other for other in items if str(other.issue_id) in wanted and other.step_id in allowed]
    if len(targets) != len(wanted):
        raise WorkflowError(f"{item.step.name} can only send work back to {_names(item.step.send_back_to.all())}.")
    bug_name = (bug_name or "").strip()
    if item.step.send_back_needs_bug and not (bug_id or bug_name):
        raise WorkflowError("Link a bug or name a new one.")

    actor_name = ""
    with transaction.atomic(), _busy():
        bug = None
        if bug_id:
            bug = Issue.issue_objects.filter(pk=bug_id, project_id=item.project_id).first()
            if not bug:
                raise WorkflowError("Pick a work item from this project as the bug.")
        elif bug_name:
            bug = Issue.objects.create(
                project_id=item.project_id,
                workspace_id=item.workspace_id,
                name=bug_name[:255],
                parent_id=item.feature_id,
                state=state_for(item.project_id, UNSTARTED),
            )
            label = _bug_label(item.project_id, item.workspace_id)
            if label:
                IssueLabel.objects.create(issue=bug, label=label, project_id=item.project_id)
            for assignee_id in set(
                IssueAssignee.objects.filter(issue_id__in=[t.issue_id for t in targets]).values_list(
                    "assignee_id", flat=True
                )
            ):
                IssueAssignee.objects.create(issue=bug, assignee_id=assignee_id, project_id=item.project_id)
            _log("issue.activity.created", bug, actor_id, {"name": bug.name})

        from plane.db.models import User

        actor = User.objects.filter(pk=actor_id).first()
        actor_name = actor.display_name if actor else ""
        for target in targets:
            if bug:
                linked = IssueRelation.objects.filter(issue=bug, related_issue=target.issue).exists() or (
                    IssueRelation.objects.filter(issue=target.issue, related_issue=bug).exists()
                )
                if not linked and bug.id != target.issue_id:
                    IssueRelation.objects.create(
                        issue=bug, related_issue=target.issue, relation_type="relates_to", project_id=item.project_id
                    )
            _move(target.issue, STARTED, actor_id)
            target.rework_count += 1
            target.save(update_fields=["rework_count", "updated_at"])
            note = f"Sent back from {escape(item.step.name)}"
            if actor_name:
                note += f" by {escape(actor_name)}"
            html = f"<p><strong>{note}:</strong> {escape(reason)}</p>"
            if bug:
                html += f"<p>Bug: {escape(_ref(bug))}</p>"
            comment = IssueComment.objects.create(
                issue=target.issue, project_id=item.project_id, actor_id=actor_id, comment_html=html
            )
            _log(
                "comment.activity.created",
                target.issue,
                actor_id,
                {"id": str(comment.id), "comment_html": comment.comment_html},
            )

        steps = active_steps(item.project_id)
        waiting = _downstream({target.step_id for target in targets}, steps) | {item.step_id}
        target_ids = {target.id for target in targets}
        for other in items:
            if other.id in target_ids or other.step_id not in waiting:
                continue
            if _group(other) not in (BACKLOG, CANCELLED):
                _move(other.issue, BACKLOG, actor_id)
        sync_feature(item.feature_id, actor_id)
    return targets, bug


def _names(steps):
    return ", ".join(step.name for step in steps if step.deleted_at is None) or "no step"


def _ref(issue):
    identifier = getattr(issue.project, "identifier", "")
    return f"{identifier}-{issue.sequence_id} {issue.name}" if identifier else issue.name
