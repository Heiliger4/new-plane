"""
The workspace's trackers (QA, Security, Call center, its own) and what each one sets for all the projects that use
it: its rules (bug fields, evidence, environments), result values, defect statuses, severities, priorities and labels.
A workspace gets the default trackers, and a tracker its default lists, the first time they are read.
"""

from django.db import IntegrityError

from plane.db.models import QaBug, QaDefectStatus, QaOption, QaResultValue, QaTracker, QaWorkspaceSettings

from .results import BUILTIN_VALUES, Scheme

# the defect statuses every tracker starts with, as the team keeps them in Redmine:
# name, description, kind, colour, is the default
DEFAULT_STATUSES = [
    ("Open", "Reported and not assigned to anyone to fix yet.", "open", "#3A7BD5", True),
    ("In Progress", "Assigned to a developer for a fix.", "in_progress", "#D98E04", False),
    ("Ready for Test", "Fixed and waiting for a QA to retest it.", "ready_for_test", "#7B61FF", False),
    ("Failed", "Retested and still failing.", "failed", "#B42318", False),
    ("Passed", "Retested and working.", "passed", "#2E8B57", False),
    ("Blocked", "Cannot be retested: something blocks it.", "blocked", "#8A8F98", False),
]


# the trackers every workspace starts with: key, name, prefix, colour, has test cases
# a help desk's first-response and resolve times (minutes) by priority, until its settings change them
DEFAULT_SLA = {
    "urgent": {"first_response": 15, "resolve": 240},
    "high": {"first_response": 60, "resolve": 480},
    "medium": {"first_response": 240, "resolve": 1440},
    "low": {"first_response": 480, "resolve": 4320},
}
# trackers that start as a help desk
HELPDESK_KEYS = {"call_center"}

DEFAULT_TRACKERS = [
    ("qa", "QA", "BUG", "#A03A43", True),
    ("security", "Security", "SEC", "#B42318", False),
    ("call_center", "Call center", "CC", "#3A7BD5", False),
]


def ensure_trackers(workspace_id):
    """The workspace's trackers in order, made the first time."""
    trackers = list(QaTracker.objects.filter(workspace_id=workspace_id).order_by("sort_order", "created_at"))
    if trackers:
        return trackers
    QaTracker.objects.bulk_create(
        [
            QaTracker(
                workspace_id=workspace_id,
                key=key,
                name=name,
                prefix=prefix,
                color=color,
                has_test_cases=has_test_cases,
                is_helpdesk=key in HELPDESK_KEYS,
                sla=DEFAULT_SLA if key in HELPDESK_KEYS else {},
                sort_order=(index + 1) * 1000,
            )
            for index, (key, name, prefix, color, has_test_cases) in enumerate(DEFAULT_TRACKERS)
        ],
        ignore_conflicts=True,
    )
    return list(QaTracker.objects.filter(workspace_id=workspace_id).order_by("sort_order", "created_at"))


def get_tracker_settings(tracker):
    """The tracker's rules, created with the defaults the first time."""
    settings = QaWorkspaceSettings.objects.filter(tracker=tracker).first()
    if settings is None:
        try:
            settings = QaWorkspaceSettings.objects.create(
                workspace_id=tracker.workspace_id, tracker=tracker, required_bug_fields=["priority"]
            )
        except IntegrityError:
            settings = QaWorkspaceSettings.objects.get(tracker=tracker)
    return settings


def ensure_result_values(tracker):
    """The tracker's result values in order, creating the built-in ones the first time."""
    values = list(QaResultValue.objects.filter(tracker=tracker).order_by("sort_order", "created_at"))
    if values:
        return values
    QaResultValue.objects.bulk_create(
        [
            QaResultValue(
                workspace_id=tracker.workspace_id,
                tracker=tracker,
                key=key,
                label=label,
                description=description,
                counts_as=counts_as,
                tone=tone,
                shortcut=shortcut,
                sort_order=(index + 1) * 1000,
            )
            for index, (key, label, description, counts_as, tone, shortcut) in enumerate(BUILTIN_VALUES)
        ],
        ignore_conflicts=True,
    )
    return list(QaResultValue.objects.filter(tracker=tracker).order_by("sort_order", "created_at"))


def result_scheme(tracker):
    """The result values and severities of a tracker, as runs, import and export read them."""
    values = ensure_result_values(tracker)
    severities = ensure_options(tracker, QaOption.Kind.SEVERITY)
    return Scheme(
        ((v.key, v.label, v.counts_as) for v in values),
        {v.key: v.description for v in values},
        [(s.key, s.name) for s in severities],
    )


def ensure_defect_statuses(tracker):
    """The tracker's defect statuses in order, made the first time. Its bugs without one get the default."""
    statuses = list(QaDefectStatus.objects.filter(tracker=tracker).order_by("sort_order", "created_at"))
    if not statuses:
        QaDefectStatus.objects.bulk_create(
            [
                QaDefectStatus(
                    workspace_id=tracker.workspace_id,
                    tracker=tracker,
                    name=name,
                    description=description,
                    kind=kind,
                    color=color,
                    is_default=is_default,
                    sort_order=(index + 1) * 1000,
                )
                for index, (name, description, kind, color, is_default) in enumerate(DEFAULT_STATUSES)
            ],
            ignore_conflicts=True,
        )
        statuses = list(QaDefectStatus.objects.filter(tracker=tracker).order_by("sort_order", "created_at"))
    default = default_status(statuses)
    if default is not None:
        QaBug.objects.filter(tracker=tracker, status__isnull=True).update(status=default)
    return statuses


def default_status(statuses):
    return next((s for s in statuses if s.is_default), None) or (statuses[0] if statuses else None)


# the severities, priorities and labels every tracker starts with: key, name, colour, extra fields
DEFAULT_OPTIONS = {
    QaOption.Kind.SEVERITY: [
        ("critical", "Critical", "#B42318", {"needs_evidence": True}),
        ("major", "Major", "#D98E04", {"needs_evidence": True}),
        ("minor", "Minor", "#6B7280", {}),
        ("ui", "UI", "#3A7BD5", {}),
    ],
    QaOption.Kind.PRIORITY: [
        ("urgent", "Urgent", "#B42318", {"issue_priority": "urgent"}),
        ("high", "High", "#D98E04", {"issue_priority": "high"}),
        ("medium", "Medium", "#3A7BD5", {"issue_priority": "medium"}),
        ("low", "Low", "#6B7280", {"issue_priority": "low"}),
    ],
    QaOption.Kind.LABEL: [
        ("functional", "Functional", "#3A7BD5", {}),
        ("ui", "UI", "#7B61FF", {}),
        ("performance", "Performance", "#D98E04", {}),
        ("security", "Security", "#B42318", {}),
    ],
}


def ensure_options(tracker, kind):
    """The tracker's values of one list (severity, priority or label) in order, made the first time."""
    options = list(QaOption.objects.filter(tracker=tracker, kind=kind).order_by("sort_order", "created_at"))
    if options:
        return options
    QaOption.objects.bulk_create(
        [
            QaOption(
                workspace_id=tracker.workspace_id,
                tracker=tracker,
                kind=kind,
                key=key,
                name=name,
                color=color,
                sort_order=(index + 1) * 1000,
                **extra,
            )
            for index, (key, name, color, extra) in enumerate(DEFAULT_OPTIONS[kind])
        ],
        ignore_conflicts=True,
    )
    return list(QaOption.objects.filter(tracker=tracker, kind=kind).order_by("sort_order", "created_at"))


def options_by_key(tracker, kind):
    return {option.key: option for option in ensure_options(tracker, kind)}
