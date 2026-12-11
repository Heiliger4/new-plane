"""
Missed deadlines: the approved deadline of a work item, the delay cases opened when one is missed, and the decisions
on them. Everything here is history that is only ever added to: the API never edits or deletes a decision or a
deadline change, and a case and its history outlive the work item (they keep its identifier and name as text and
lose only the link when the work item is deleted).
"""

# Python imports
from datetime import time

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_save
from django.dispatch import receiver

# Module imports
from .base import BaseModel

# a due date without a due time is due at the end of the working day
DEFAULT_DUE_TIME = time(18, 0)
# when team leads and directors hear who in their teamspace became idle (the workspace's time)
DEFAULT_IDLE_ALERT_TIME = time(9, 0)


class WorkspaceDeadlineSetting(BaseModel):
    """Deadline approvals for a workspace: always on (made the first time it is needed); admins set each step's time."""

    workspace = models.OneToOneField("db.Workspace", on_delete=models.CASCADE, related_name="deadline_setting")
    # always true now (approvals can no longer be switched off); kept so an older release still reads it
    enabled = models.BooleanField(default=True)
    # when the workspace's deadlines started to count: only deadlines missed from then on open cases
    enabled_at = models.DateTimeField(null=True, blank=True)
    # no longer used (a work item is overdue the day after its due date); kept so an older release still reads it
    grace_days = models.PositiveSmallIntegerField(default=0)
    # working days each step (the developer's justification, each approval) gets before it escalates
    step_days = models.PositiveSmallIntegerField(default=2)
    # Working days a rework gets: its rework due date starts there, and a later one needs approval
    rework_days = models.PositiveSmallIntegerField(default=2, db_default=2)
    # Whether people outside the teamspaces that send work back may too (their rework dates always need approval)
    others_can_send_back = models.BooleanField(default=False, db_default=False)
    # Days off (holidays) the working days skip, besides Saturdays and Sundays: [{"from": "2027-01-07", "to": ...}],
    # a single day with from and to the same
    days_off = models.JSONField(default=list, db_default=[], blank=True)
    # a due date without a due time is due at this time of day (the workspace's time)
    default_due_time = models.TimeField(default=DEFAULT_DUE_TIME, db_default=DEFAULT_DUE_TIME)
    # the workspace's day (in its time zone) whose evening report of missed deadlines went out: once a day, however
    # often the hourly check runs
    report_sent_on = models.DateField(null=True, blank=True)
    # the idle people alert: the time of day it goes out, the workspace's day it last went out, and who was idle then
    # (only people who became idle since are in the next one)
    idle_alert_time = models.TimeField(default=DEFAULT_IDLE_ALERT_TIME, db_default=DEFAULT_IDLE_ALERT_TIME)
    idle_alert_sent_on = models.DateField(null=True, blank=True)
    idle_alerted_ids = models.JSONField(default=list, db_default=[], blank=True)

    class Meta:
        verbose_name = "Workspace Deadline Setting"
        verbose_name_plural = "Workspace Deadline Settings"
        db_table = "workspace_deadline_settings"

    def __str__(self):
        return f"{self.workspace_id} deadlines {'on' if self.enabled else 'off'}"


class DeadlineReportRecipient(BaseModel):
    """
    One person's evening report of missed deadlines in a workspace, as admins set it (Settings, Notifications, the
    "Daily report" chip on their row). A person without a row gets the usual report: their own work items and their
    people's. Teamspaces whose members all get their report are set on the teamspace (`GlobalTeam.daily_report`).
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="deadline_report_recipients")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deadline_report_settings"
    )
    # the usual report: their own work items, and their people's when they lead, direct or are CTO
    own = models.BooleanField(default=True)
    # every missed work item in the workspace
    all_teamspaces = models.BooleanField(default=False)
    # the missed work items of these teamspaces' people
    teamspaces = models.ManyToManyField("db.GlobalTeam", blank=True, related_name="deadline_report_recipients")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "member"],
                condition=Q(deleted_at__isnull=True),
                name="deadline_report_recipient_unique_member_when_deleted_at_null",
            )
        ]
        verbose_name = "Deadline Report Recipient"
        verbose_name_plural = "Deadline Report Recipients"
        db_table = "deadline_report_recipients"

    def __str__(self):
        return f"{self.member_id} daily report in {self.workspace_id}"


class DeadlineChangeStatus(models.TextChoices):
    APPROVED = "approved", "Approved"
    PENDING = "pending", "Pending"
    REJECTED = "rejected", "Rejected"
    # a newer change came before anyone decided on this one
    SUPERSEDED = "superseded", "Superseded"


class WorkItemDeadline(BaseModel):
    """One change of a work item's due date: who made it, and whether it is an approved deadline."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="work_item_deadlines")
    project = models.ForeignKey(
        "db.Project", on_delete=models.SET_NULL, null=True, blank=True, related_name="work_item_deadlines"
    )
    issue = models.ForeignKey(
        "db.Issue", on_delete=models.SET_NULL, null=True, blank=True, related_name="deadline_changes"
    )
    # kept as text so the history reads the same after the work item is deleted
    issue_identifier = models.CharField(max_length=64, blank=True, default="")
    issue_name = models.CharField(max_length=512, blank=True, default="")
    target_date = models.DateField(null=True, blank=True)
    previous_date = models.DateField(null=True, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="deadline_requests"
    )
    reason = models.TextField(blank=True, default="")
    status = models.CharField(max_length=16, choices=DeadlineChangeStatus.choices, default=DeadlineChangeStatus.PENDING)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="deadline_decisions"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True, default="")
    # the rank of whoever set it (0 member, 1 team lead, 2 director, 3 CTO, 4 admin): someone of a lower rank can't
    # change the due date again while deadline approvals are on
    level = models.PositiveSmallIntegerField(default=0)
    # "rework" or "resume": a later date asked for when work was sent back or taken off hold ("" for any other)
    kind = models.CharField(max_length=16, blank=True, default="", db_default="")

    class Meta:
        verbose_name = "Work Item Deadline"
        verbose_name_plural = "Work Item Deadlines"
        db_table = "work_item_deadlines"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["issue", "created_at"], name="wi_deadline_issue_idx"),
            models.Index(fields=["workspace", "status"], name="wi_deadline_status_idx"),
        ]

    def __str__(self):
        return f"{self.issue_identifier} {self.previous_date} -> {self.target_date} ({self.status})"


class WorkStretchKind(models.TextChoices):
    # moved to a state of another teamspace
    HANDOFF = "handoff", "Handed over"
    # moved back to a teamspace it was with before, for rework
    SEND_BACK = "send_back", "Sent back"
    # taken off hold
    RESUME = "resume", "Taken off hold"


class WorkStretch(BaseModel):
    """
    One stretch of a work item's work: it starts when the item is handed over to another teamspace's state, sent back
    for rework or taken off hold, with its own assignees and due date. The stretch before it ended then: on time when
    that was by its due date.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="work_stretches")
    project = models.ForeignKey(
        "db.Project", on_delete=models.SET_NULL, null=True, blank=True, related_name="work_stretches"
    )
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="work_stretches")
    kind = models.CharField(max_length=16, choices=WorkStretchKind.choices)
    from_state = models.ForeignKey(
        "db.State", on_delete=models.SET_NULL, null=True, blank=True, related_name="stretches_left"
    )
    to_state = models.ForeignKey(
        "db.State", on_delete=models.SET_NULL, null=True, blank=True, related_name="stretches_entered"
    )
    # the project teamspaces of the states left and entered (empty: everyone's)
    from_team_ids = models.JSONField(default=list)
    team_ids = models.JSONField(default=list)
    previous_assignee_ids = models.JSONField(default=list)
    assignee_ids = models.JSONField(default=list)
    previous_due_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    # a later due date asked for, waiting for approval (the due date applies meanwhile)
    requested_due_date = models.DateField(null=True, blank=True)
    # whether the stretch it ended was finished by its due date (None: it had none)
    previous_on_time = models.BooleanField(null=True, blank=True)
    note = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "Work Stretch"
        verbose_name_plural = "Work Stretches"
        db_table = "work_stretches"
        ordering = ("created_at",)
        indexes = [models.Index(fields=["issue", "created_at"], name="work_stretch_issue_idx")]

    def __str__(self):
        return f"{self.issue_id} {self.kind} {self.created_at}"


class DelayCaseStatus(models.TextChoices):
    AWAITING_JUSTIFICATION = "awaiting_justification", "Awaiting justification"
    PENDING_LEAD = "pending_lead", "Pending team lead"
    PENDING_DIRECTOR = "pending_director", "Pending director"
    PENDING_CTO = "pending_cto", "Pending CTO"
    # nobody holds a role in the chain: workspace admins decide
    PENDING_ADMIN = "pending_admin", "Pending admin"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    # the work item was deleted before the case was decided
    CANCELLED = "cancelled", "Cancelled"


OPEN_CASE_STATUSES = (
    DelayCaseStatus.AWAITING_JUSTIFICATION,
    DelayCaseStatus.PENDING_LEAD,
    DelayCaseStatus.PENDING_DIRECTOR,
    DelayCaseStatus.PENDING_CTO,
    DelayCaseStatus.PENDING_ADMIN,
)


class DelayCategory(models.TextChoices):
    BLOCKED = "blocked", "Blocked by another work item"
    SCOPE_CHANGE = "scope_change", "Scope changed"
    THIRD_PARTY = "third_party", "Waiting on a third party"
    UNDERESTIMATED = "underestimated", "Underestimated"
    OTHER = "other", "Other"


class DelayCase(BaseModel):
    """A developer missed a work item's approved deadline: their justification and its way up the approval chain."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="delay_cases")
    project = models.ForeignKey(
        "db.Project", on_delete=models.SET_NULL, null=True, blank=True, related_name="delay_cases"
    )
    issue = models.ForeignKey("db.Issue", on_delete=models.SET_NULL, null=True, blank=True, related_name="delay_cases")
    issue_identifier = models.CharField(max_length=64, blank=True, default="")
    issue_name = models.CharField(max_length=512, blank=True, default="")
    developer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="delay_cases"
    )
    developer_name = models.CharField(max_length=255, blank=True, default="")
    # the approved deadline that was missed
    missed_date = models.DateField()
    status = models.CharField(
        max_length=32, choices=DelayCaseStatus.choices, default=DelayCaseStatus.AWAITING_JUSTIFICATION
    )
    justification = models.TextField(blank=True, default="")
    category = models.CharField(max_length=32, choices=DelayCategory.choices, blank=True, default="")
    # the new due date the developer asks for; it becomes the work item's approved due date when the case is approved
    requested_date = models.DateField(null=True, blank=True)
    # how often an approver sent it back to the developer (after 2, only approve or reject remain)
    return_count = models.PositiveSmallIntegerField(default=0)
    # who may act on the current step (ids as text), and everyone who ever could or did: for "waiting on me" and
    # who may see the case
    current_approver_ids = models.JSONField(default=list, blank=True)
    participant_ids = models.JSONField(default=list, blank=True)
    step_started_at = models.DateTimeField(null=True, blank=True)
    step_due_at = models.DateTimeField(null=True, blank=True)
    escalated_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    # days between the missed deadline and completion (or today while open); frozen when the case closes
    days_late = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Delay Case"
        verbose_name_plural = "Delay Cases"
        db_table = "delay_cases"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["issue", "developer", "missed_date"],
                condition=Q(deleted_at__isnull=True),
                name="delay_case_unique_issue_developer_date",
            )
        ]
        indexes = [
            models.Index(fields=["workspace", "status"], name="delay_case_status_idx"),
            models.Index(fields=["developer", "status"], name="delay_case_developer_idx"),
        ]

    def __str__(self):
        return f"{self.issue_identifier} {self.developer_name} missed {self.missed_date} ({self.status})"

    @property
    def is_open(self):
        return self.status in OPEN_CASE_STATUSES


class DelayDecisionKind(models.TextChoices):
    OPENED = "opened", "Opened"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    RETURNED = "returned", "Returned"
    REJECTED = "rejected", "Rejected"
    SKIPPED = "skipped", "Skipped"
    ESCALATED = "escalated", "Escalated"
    # the director sent it on to the CTO instead of deciding it
    FORWARDED = "forwarded", "Sent to the CTO"
    REASSIGNED = "reassigned", "Reassigned"
    CANCELLED = "cancelled", "Cancelled"


class DelayDecision(BaseModel):
    """One step of a delay case's history, with who acted, as which role, when and why. Only ever added."""

    case = models.ForeignKey(DelayCase, on_delete=models.CASCADE, related_name="decisions")
    # developer, team_lead, director, cto, admin, or system for what the app did by itself
    step = models.CharField(max_length=32)
    decision = models.CharField(max_length=16, choices=DelayDecisionKind.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="delay_decisions"
    )
    actor_name = models.CharField(max_length=255, blank=True, default="")
    acting_as = models.CharField(max_length=32, blank=True, default="")
    comment = models.TextField(blank=True, default="")
    # the justification as it stood at this step (a resubmission is a new row; earlier versions stay readable)
    justification = models.TextField(blank=True, default="")
    category = models.CharField(max_length=32, blank=True, default="")
    # the due date proposed at this step (the developer's, or the one an approver kept or set)
    date = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "Delay Decision"
        verbose_name_plural = "Delay Decisions"
        db_table = "delay_decisions"
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.case_id} {self.step} {self.decision}"


@receiver(post_save, sender="db.Issue", dispatch_uid="deadline_cases_end_with_their_work_item")
def end_cases_of_deleted_work_item(sender, instance, **kwargs):
    """A work item deleted: its open delay cases are cancelled at once (nobody can act on them any more)."""
    if instance.deleted_at is None:
        return
    from plane.utils.deadlines.cases import cancel_open_cases

    cancel_open_cases(DelayCase.objects.filter(issue_id=instance.pk), "The work item was deleted")


@receiver(post_save, sender="db.Project", dispatch_uid="deadline_cases_end_with_their_project")
def end_cases_of_deleted_project(sender, instance, **kwargs):
    """A project deleted or archived: the open delay cases of its work items are cancelled at once."""
    if instance.deleted_at is None and instance.archived_at is None:
        return
    from plane.utils.deadlines.cases import cancel_open_cases

    reason = "The project was deleted" if instance.deleted_at is not None else "The project was archived"
    cancel_open_cases(DelayCase.objects.filter(project_id=instance.pk), reason)
