# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

from .project import ProjectBaseModel
from .workspace import WorkspaceBaseModel


class QaResult(models.TextChoices):
    """The test result values of the ELST test case template, kept with the same meaning."""

    NOT_EXECUTED = "not_executed", "Not Executed"
    PASSED = "passed", "Passed"
    PASSED_REMARK = "passed_remark", "Passed/Remark"
    FAILED = "failed", "Failed"
    BLOCKED_TEST_DATA = "blocked_t", "Blocked/T"
    BLOCKED_CORE = "blocked_c", "Blocked/C"
    BLOCKED_FAILED_CASE = "blocked_f", "Blocked/F"
    BLOCKED_NOT_IMPLEMENTED = "blocked_n", "Blocked/N"
    DEFERRED = "deferred", "Deferred"
    NOT_APPLICABLE = "na", "N/A"


class QaCategory(models.TextChoices):
    """A test case's category. When the case fails it becomes the bug's severity."""

    CRITICAL = "critical", "Critical"
    MAJOR = "major", "Major"
    MINOR = "minor", "Minor"
    UI = "ui", "UI"


class QaTracker(WorkspaceBaseModel):
    """
    A kind of issue the workspace tracks (QA, Security, Call center, or its own): each has its own settings, lists
    (result values, statuses, severities, priorities, labels) and issues, and may have test cases and test runs.
    Projects choose the trackers they use.
    """

    name = models.CharField(max_length=64)
    key = models.CharField(max_length=32)
    # shown before an issue's number, like BUG-12 or SEC-3
    prefix = models.CharField(max_length=8, default="BUG")
    description = models.CharField(max_length=255, blank=True, default="")
    color = models.CharField(max_length=7, default="#A03A43")
    has_test_cases = models.BooleanField(default=False)
    # a help desk (Call center): an inbox with queues and SLA timers, a conversation per ticket, macros and a FAQ
    is_helpdesk = models.BooleanField(default=False, db_default=False)
    # per priority key: {"first_response": minutes, "resolve": minutes}
    sla = models.JSONField(default=dict, blank=True)
    # the teamspaces that work this tracker: it is on in every project where one of them is enabled. With none, each
    # project turns it on by hand.
    teams = models.ManyToManyField("db.GlobalTeam", blank=True, related_name="qa_trackers")
    # per tab (overview, cases, runs, issues, report): {"view": [teamspace ids], "edit": [...]}; an empty list is
    # every project member (plane.qa.access)
    permissions = models.JSONField(default=dict, blank=True)
    sort_order = models.FloatField(default=65535)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "key"],
                condition=Q(deleted_at__isnull=True),
                name="qa_tracker_unique_workspace_key_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Tracker"
        verbose_name_plural = "QA Trackers"
        db_table = "qa_trackers"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return f"{self.name} <{self.workspace_id}>"


def default_environments():
    return ["Dev", "QA", "UAT", "Staging", "Production"]


def default_platforms():
    return ["Android", "iOS", "Browser"]


class QaWorkspaceSettings(WorkspaceBaseModel):
    """
    The QA rules of a workspace, the same for all its projects: bug fields, evidence and time tracking. One row per
    workspace, created when QA is first used. The result values and defect statuses are workspace-wide too.
    """

    class EvidenceRequired(models.TextChoices):
        NEVER = "never", "Never"
        CRITICAL_MAJOR = "critical_major", "Critical and Major"
        EVERY = "every", "Every bug"

    # the tracker it belongs to (QA, Security, Call center ...)
    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="settings")
    # when off, QA bugs show no estimate, due date or time logging, only priority
    bug_time_tracking = models.BooleanField(default=False)
    evidence_jam_enabled = models.BooleanField(default=True)
    evidence_play_inline = models.BooleanField(default=True)
    evidence_images_enabled = models.BooleanField(default=True)
    evidence_image_max_mb = models.PositiveSmallIntegerField(default=10)
    evidence_images_per_case = models.PositiveSmallIntegerField(default=10)
    evidence_required = models.CharField(
        max_length=20, choices=EvidenceRequired.choices, default=EvidenceRequired.NEVER
    )
    evidence_carry_to_bug = models.BooleanField(default=True)
    # names of the bug fields a QA must fill in before a bug can be created (priority is always on)
    required_bug_fields = models.JSONField(default=list, blank=True)
    # where a build is tested (UAT, QA, Staging ...): what runs and bugs pick their environment from
    environments = models.JSONField(default=default_environments, blank=True)
    # where it is tested (Android, iOS, Browser ...): a run is made for each platform chosen
    platforms = models.JSONField(default=default_platforms, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tracker"],
                condition=Q(deleted_at__isnull=True),
                name="qa_workspace_settings_unique_tracker_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Workspace Settings"
        verbose_name_plural = "QA Workspace Settings"
        db_table = "qa_workspace_settings"

    def __str__(self):
        return f"QA settings <{self.workspace_id}>"


class QaProjectSettings(ProjectBaseModel):
    """What one project sets for itself in QA: its case ID prefix, its trackers and where "Add to defect" shows.
    The rest is in QaWorkspaceSettings."""

    case_id_prefix = models.CharField(max_length=12, default="TC-")
    # the workspace's trackers this project uses
    trackers = models.ManyToManyField("db.QaTracker", blank=True, related_name="project_settings")
    # "Add to defect" on work items: shown when on, in these states (none chosen: every state)
    defect_from_work_item = models.BooleanField(default=False)
    defect_from_work_item_state_ids = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project"],
                condition=Q(deleted_at__isnull=True),
                name="qa_project_settings_unique_project_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Project Settings"
        verbose_name_plural = "QA Project Settings"
        db_table = "qa_project_settings"

    def __str__(self):
        return f"QA settings <{self.project_id}>"


class QaResultValue(WorkspaceBaseModel):
    """
    A result a QA can record on a case in a run (Passed, Failed, Blocked/T ...), edited in the workspace's QA settings.
    key is what a test result stores and never changes; counts_as says where it is added in the totals.
    """

    class CountsAs(models.TextChoices):
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        BLOCKED = "blocked", "Blocked"
        EXECUTED = "executed", "Executed"
        NOT_RUN = "not_run", "Not run"

    class Tone(models.TextChoices):
        GREEN = "green", "Green"
        RED = "red", "Red"
        AMBER = "amber", "Amber"
        BLUE = "blue", "Blue"
        PURPLE = "purple", "Purple"
        GRAY = "gray", "Gray"

    # the tracker it belongs to (QA, Security, Call center ...)
    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="result_values")
    key = models.CharField(max_length=32)
    label = models.CharField(max_length=64)
    description = models.CharField(max_length=255, blank=True, default="")
    counts_as = models.CharField(max_length=16, choices=CountsAs.choices)
    tone = models.CharField(max_length=16, choices=Tone.choices, default=Tone.GRAY)
    # the key that records it on the test case page (one letter), or empty
    shortcut = models.CharField(max_length=1, blank=True, default="")
    sort_order = models.FloatField(default=65535)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tracker", "key"],
                condition=Q(deleted_at__isnull=True),
                name="qa_result_value_unique_tracker_key_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Result Value"
        verbose_name_plural = "QA Result Values"
        db_table = "qa_result_values"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return f"{self.label} <{self.workspace_id}>"


class QaOption(WorkspaceBaseModel):
    """
    A value of an editable QA list of the workspace: a severity, a priority or a label, with its colour. key is what
    cases and bugs store and never changes.
    """

    class Kind(models.TextChoices):
        SEVERITY = "severity", "Severity"
        PRIORITY = "priority", "Priority"
        LABEL = "label", "Label"

    class IssuePriority(models.TextChoices):
        URGENT = "urgent", "Urgent"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"
        NONE = "none", "None"

    # the tracker it belongs to (QA, Security, Call center ...)
    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="options")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    key = models.CharField(max_length=32)
    name = models.CharField(max_length=64)
    color = models.CharField(max_length=7, default="#8A8F98")
    sort_order = models.FloatField(default=65535)
    # severity: a bug of this severity needs evidence when the evidence rule is "by severity"
    needs_evidence = models.BooleanField(default=False)
    # priority: the work item priority a bug of this priority gets
    issue_priority = models.CharField(max_length=16, choices=IssuePriority.choices, default=IssuePriority.NONE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tracker", "kind", "key"],
                condition=Q(deleted_at__isnull=True),
                name="qa_option_unique_tracker_kind_key_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Option"
        verbose_name_plural = "QA Options"
        db_table = "qa_options"
        ordering = ("kind", "sort_order", "created_at")

    def __str__(self):
        return f"{self.kind}: {self.name} <{self.workspace_id}>"


class QaDefectStatus(WorkspaceBaseModel):
    """
    A step of a defect's life (Open, In Progress, Ready for Test, Failed, Passed, Blocked), edited in the workspace's
    QA settings. kind says what the step means: setting a defect to a passed or failed step records that result on
    its case in an open test run.
    """

    class Kind(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        READY_FOR_TEST = "ready_for_test", "Ready for test"
        FAILED = "failed", "Failed retest"
        PASSED = "passed", "Passed retest"
        BLOCKED = "blocked", "Blocked"
        CLOSED = "closed", "Closed"

    # the tracker it belongs to (QA, Security, Call center ...)
    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="statuses")
    name = models.CharField(max_length=64)
    description = models.CharField(max_length=255, blank=True, default="")
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.OPEN)
    color = models.CharField(max_length=7, default="#8A8F98")
    # the workflow (plane.qa.workflow), teamspace ids; an empty list is everyone in the project:
    # the teamspaces the status is for: they move issues to it, and it only shows in their "Move to" list (a
    # teamspace's own step, like Backend's "Deployed to QA", names just that teamspace) ...
    set_team_ids = models.JSONField(default=list, blank=True)
    # ... and who may change an issue while it is at this status
    edit_team_ids = models.JSONField(default=list, blank=True)
    # new defects start here; one per workspace
    is_default = models.BooleanField(default=False)
    sort_order = models.FloatField(default=65535)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tracker", "name"],
                condition=Q(deleted_at__isnull=True),
                name="qa_defect_status_unique_tracker_name_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Defect Status"
        verbose_name_plural = "QA Defect Statuses"
        db_table = "qa_defect_statuses"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return f"{self.name} <{self.workspace_id}>"


class QaService(ProjectBaseModel):
    """
    A part of a module under test (a tab of the old workbook): holds sections and test cases.
    The module is one of the project's own modules (one workbook, e.g. BPS or CPS).
    """

    # the tracker it belongs to (QA, Security, Call center ...)
    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="services")
    module = models.ForeignKey("db.Module", on_delete=models.CASCADE, related_name="qa_services")
    name = models.CharField(max_length=255)
    # the note shown on the service's tracker row (the old Overall_Tracker's Remark)
    remark = models.TextField(blank=True, default="")
    # the workbook tab it was imported from, so a second import updates instead of duplicating
    source_tab = models.CharField(max_length=255, blank=True, default="")
    sort_order = models.FloatField(default=65535)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["module", "tracker", "name"],
                condition=Q(deleted_at__isnull=True),
                name="qa_service_unique_module_tracker_name_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Service"
        verbose_name_plural = "QA Services"
        db_table = "qa_services"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return f"{self.name} <{self.project_id}>"


class QaSection(ProjectBaseModel):
    """A heading that groups test cases inside a service. It is not counted."""

    service = models.ForeignKey(QaService, on_delete=models.CASCADE, related_name="sections")
    name = models.CharField(max_length=500)
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "QA Section"
        verbose_name_plural = "QA Sections"
        db_table = "qa_sections"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return f"{self.name} <{self.service_id}>"


class QaTestCase(ProjectBaseModel):
    """One test case. Its number is unique inside its service (shown as TC-7)."""

    service = models.ForeignKey(QaService, on_delete=models.CASCADE, related_name="cases")
    section = models.ForeignKey(QaSection, on_delete=models.SET_NULL, null=True, blank=True, related_name="cases")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=500)
    description = models.TextField(blank=True, default="")
    # a severity key of the workspace (QaOption, kind severity); when the case fails it becomes the bug's severity
    category = models.CharField(max_length=32, blank=True, default="")
    automation = models.BooleanField(default=False)
    precondition = models.TextField(blank=True, default="")
    steps = models.TextField(blank=True, default="")
    expected_result = models.TextField(blank=True, default="")
    is_smoke = models.BooleanField(default=False)
    sort_order = models.FloatField(default=65535)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["service", "number"],
                condition=Q(deleted_at__isnull=True),
                name="qa_test_case_unique_service_number_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Test Case"
        verbose_name_plural = "QA Test Cases"
        db_table = "qa_test_cases"
        ordering = ("sort_order", "number")

    def __str__(self):
        return f"{self.service_id} #{self.number} {self.title}"


class QaTestRun(ProjectBaseModel):
    """A testing round (Regression 6, Smoke 12). Each run keeps its own results; a closed run is read-only."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ACTIVE = "active", "Active"
        CLOSED = "closed", "Closed"

    class Scope(models.TextChoices):
        ALL = "all", "All cases"
        NOT_PASSED = "not_passed", "Cases that did not pass in an earlier run"
        SMOKE = "smoke", "Smoke set"

    # the tracker it belongs to (QA, Security, Call center ...)
    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="runs")
    module = models.ForeignKey("db.Module", on_delete=models.CASCADE, related_name="qa_runs")
    name = models.CharField(max_length=255)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PLANNED)
    scope = models.CharField(max_length=16, choices=Scope.choices, default=Scope.ALL)
    source_run = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="follow_up_runs"
    )
    build = models.CharField(max_length=255, blank=True, default="")
    environment = models.CharField(max_length=64, blank=True, default="")
    # the platform this run tests on (one of the tracker's platforms), or blank
    platform = models.CharField(max_length=64, blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["module", "tracker", "name"],
                condition=Q(deleted_at__isnull=True),
                name="qa_test_run_unique_module_tracker_name_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Test Run"
        verbose_name_plural = "QA Test Runs"
        db_table = "qa_test_runs"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.name} <{self.project_id}>"


class QaTestResult(ProjectBaseModel):
    """A test case's place in a run, with its result. A row exists for every case in the run's scope."""

    run = models.ForeignKey(QaTestRun, on_delete=models.CASCADE, related_name="results")
    case = models.ForeignKey(QaTestCase, on_delete=models.CASCADE, related_name="results")
    # a QaResultValue key of the workspace (the built-in keys are the QaResult values)
    result = models.CharField(max_length=32, default=QaResult.NOT_EXECUTED)
    remark = models.TextField(blank=True, default="")
    assigned_qa = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_assigned_results"
    )
    executed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_executed_results"
    )
    executed_at = models.DateTimeField(null=True, blank=True)
    # the bug raised from this failed case
    issue = models.ForeignKey(
        "db.Issue", on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_test_results"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["run", "case"],
                condition=Q(deleted_at__isnull=True),
                name="qa_test_result_unique_run_case_when_deleted_at_null",
            )
        ]
        indexes = [models.Index(fields=["run", "result"], name="qa_result_run_result_idx")]
        verbose_name = "QA Test Result"
        verbose_name_plural = "QA Test Results"
        db_table = "qa_test_results"
        ordering = ("case__sort_order", "case__number")

    def __str__(self):
        return f"{self.run_id} {self.case_id} {self.result}"


class QaEvidence(ProjectBaseModel):
    """A Jam recording link or an image attached to a test result."""

    class Kind(models.TextChoices):
        JAM = "jam", "Jam recording"
        IMAGE = "image", "Image"

    # a case's result in a run, or a bug (a defect found outside the test cases has only the bug)
    test_result = models.ForeignKey(
        QaTestResult, on_delete=models.CASCADE, related_name="evidence", null=True, blank=True
    )
    bug = models.ForeignKey("db.QaBug", on_delete=models.CASCADE, related_name="evidence", null=True, blank=True)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    url = models.URLField(max_length=1000, blank=True, default="")
    asset = models.ForeignKey(
        "db.FileAsset", on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_evidence"
    )
    caption = models.CharField(max_length=500, blank=True, default="")
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "QA Evidence"
        verbose_name_plural = "QA Evidence"
        db_table = "qa_evidence"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return f"{self.kind} <{self.test_result_id or self.bug_id}>"


class QaBug(ProjectBaseModel):
    """
    A defect found by QA, kept in QA only (it is not a work item): where it was found (a failed case, or outside the
    test cases), who it is assigned to, its severity, priority, labels and status, and its steps, expected and actual
    results. Shown as BUG-<number>.
    """

    # the tracker it belongs to (QA, Security, Call center ...)
    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="bugs")
    # the project's own count, shown as BUG-12
    number = models.PositiveIntegerField(default=0)
    title = models.CharField(max_length=255, default="")
    description = models.TextField(blank=True, default="")
    assignees = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="qa_assigned_bugs")
    # keys of the workspace's QA labels (QaOption, kind label)
    labels = models.JSONField(default=list, blank=True)
    # bugs raised before QA kept its own bugs were work items: the link to that work item, kept for reference
    issue = models.OneToOneField("db.Issue", on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_bug")
    module = models.ForeignKey("db.Module", on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_bugs")
    service = models.ForeignKey(QaService, on_delete=models.SET_NULL, null=True, blank=True, related_name="bugs")
    # raised from a work item (Add to defect): that work item, and the test cases it covers
    source_issue = models.ForeignKey(
        "db.Issue", on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_defects"
    )
    cases = models.ManyToManyField("db.QaTestCase", blank=True, related_name="defects")
    run = models.ForeignKey(QaTestRun, on_delete=models.SET_NULL, null=True, blank=True, related_name="bugs")
    # the failed case it was raised from; empty for a defect found outside the test cases
    test_result = models.OneToOneField(
        QaTestResult, on_delete=models.SET_NULL, null=True, blank=True, related_name="bug"
    )
    # a severity key of the workspace (QaOption, kind severity)
    severity = models.CharField(max_length=32, blank=True, default="")
    # a QA priority key of the workspace (QaOption, kind priority); the work item has the matching priority
    priority = models.CharField(max_length=32, blank=True, default="")
    status = models.ForeignKey(QaDefectStatus, on_delete=models.SET_NULL, null=True, blank=True, related_name="bugs")
    # the teamspace that has it now: QA while it is tested, a dev teamspace while it is fixed
    team = models.ForeignKey("db.GlobalTeam", on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_bugs")
    # every teamspace it is assigned to; team keeps the first of them
    teams = models.ManyToManyField("db.GlobalTeam", blank=True, related_name="qa_assigned_bugs")
    found_in_build = models.CharField(max_length=255, blank=True, default="")
    environment = models.CharField(max_length=64, blank=True, default="")
    # a help desk ticket: who called, how, and their account
    caller_name = models.CharField(max_length=255, blank=True, default="", db_default="")
    caller_phone = models.CharField(max_length=64, blank=True, default="", db_default="")
    caller_channel = models.CharField(max_length=32, blank=True, default="", db_default="")
    caller_account = models.CharField(max_length=64, blank=True, default="", db_default="")
    # the first reply to the caller (the first-response SLA stops there)
    first_response_at = models.DateTimeField(null=True, blank=True)
    steps = models.TextField(blank=True, default="")
    expected_result = models.TextField(blank=True, default="")
    actual_result = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "tracker", "number"],
                condition=Q(deleted_at__isnull=True),
                name="qa_bug_unique_project_tracker_number_when_deleted_at_null",
            )
        ]
        verbose_name = "QA Bug"
        verbose_name_plural = "QA Bugs"
        db_table = "qa_bugs"
        ordering = ("-created_at",)

    def __str__(self):
        return f"BUG-{self.number} <{self.project_id}>"


class QaBugStatusChange(ProjectBaseModel):
    """One change of a defect's status, with who made it (created_by) and an optional note: the defect's history."""

    bug = models.ForeignKey(QaBug, on_delete=models.CASCADE, related_name="status_changes")
    from_status = models.ForeignKey(QaDefectStatus, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    to_status = models.ForeignKey(QaDefectStatus, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    # the names at the time, kept if a status is later renamed or deleted
    from_name = models.CharField(max_length=64, blank=True, default="")
    to_name = models.CharField(max_length=64, blank=True, default="")
    note = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "QA Bug Status Change"
        verbose_name_plural = "QA Bug Status Changes"
        db_table = "qa_bug_status_changes"
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.bug_id}: {self.from_name} -> {self.to_name}"


class QaRequest(ProjectBaseModel):
    """
    A work item sent to a tracker to be tested (the tracker's Intake). The tracker's leads accept it into a module
    (and service) with a QA and a due date, or decline it; the QA then records the outcome. It stays linked to the
    work item, which shows where it stands.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        DONE = "done", "Tested"

    class Outcome(models.TextChoices):
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        BLOCKED = "blocked", "Blocked"

    tracker = models.ForeignKey("db.QaTracker", on_delete=models.CASCADE, related_name="requests")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="qa_requests")
    note = models.TextField(blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    module = models.ForeignKey("db.Module", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    service = models.ForeignKey(QaService, on_delete=models.SET_NULL, null=True, blank=True, related_name="requests")
    assigned_qa = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="qa_requests"
    )
    due_date = models.DateField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, default="")
    outcome = models.CharField(max_length=16, choices=Outcome.choices, blank=True, default="")
    outcome_note = models.TextField(blank=True, default="")
    run = models.ForeignKey(QaTestRun, on_delete=models.SET_NULL, null=True, blank=True, related_name="requests")
    # the test case it became when accepted (in the service's "From intake" section)
    case = models.ForeignKey("db.QaTestCase", on_delete=models.SET_NULL, null=True, blank=True, related_name="requests")
    tested_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "QA Request"
        verbose_name_plural = "QA Requests"
        db_table = "qa_requests"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.issue_id} -> {self.tracker_id} ({self.status})"


class QaTicketMessage(ProjectBaseModel):
    """A help desk ticket's conversation: a reply to the caller, or an internal note only staff see."""

    class Kind(models.TextChoices):
        REPLY = "reply", "Reply"
        NOTE = "note", "Internal note"

    bug = models.ForeignKey(QaBug, on_delete=models.CASCADE, related_name="messages")
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.REPLY)
    body = models.TextField()

    class Meta:
        verbose_name = "QA Ticket Message"
        verbose_name_plural = "QA Ticket Messages"
        db_table = "qa_ticket_messages"
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.kind} <{self.bug_id}>"


class QaMacro(WorkspaceBaseModel):
    """A saved help desk answer: its text, and the status and priority it sets on the ticket."""

    tracker = models.ForeignKey(QaTracker, on_delete=models.CASCADE, related_name="macros")
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=8, choices=QaTicketMessage.Kind.choices, default=QaTicketMessage.Kind.REPLY)
    body = models.TextField(blank=True, default="")
    status = models.ForeignKey(QaDefectStatus, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    priority = models.CharField(max_length=32, blank=True, default="")
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "QA Macro"
        verbose_name_plural = "QA Macros"
        db_table = "qa_macros"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.name


class QaFaq(ProjectBaseModel):
    """A help desk question and its answer, for a tracker in a project."""

    tracker = models.ForeignKey(QaTracker, on_delete=models.CASCADE, related_name="faqs")
    question = models.CharField(max_length=500)
    answer = models.TextField(blank=True, default="")
    # the group it shows under ("Cards", "PIN & OTP" ...); empty is Other
    topic = models.CharField(max_length=64, blank=True, default="")
    # how often an agent put the answer in a reply
    use_count = models.PositiveIntegerField(default=0)
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "QA FAQ"
        verbose_name_plural = "QA FAQs"
        db_table = "qa_faqs"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.question[:60]
