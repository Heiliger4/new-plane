"""
The workspace estimate scale. Workspace admins set one six-level scale; every project gets a read-only copy
(an Estimate with is_workspace_scale) whose points keep their ids, so work items keep their level when names
change. A level's position (EstimatePoint.key, 1-6) is what counts: it picks the KPI points, which are dated
so a change only applies to work starting on or after its date.
"""

# Python imports
from datetime import date
from decimal import Decimal, InvalidOperation

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import Case, FloatField, Value, When
from django.utils import timezone

# Module imports
from plane.db.models import (
    Estimate,
    EstimatePoint,
    EstimateScalePoints,
    Issue,
    Project,
    WorkspaceEstimateScale,
)
from plane.db.models.state import StateGroup

LEVEL_COUNT = 6
DEFAULT_POINTS = [1, 2, 3, 5, 8, 10]
# The first points version covers all earlier work
BASELINE_DATE = date(2000, 1, 1)
DEFAULT_TEMPLATE = "t_shirt_sizes"
MANAGED_ESTIMATE_NAME = "Workspace estimate scale"
MAX_NAME_LENGTH = 20
MAX_POINTS = 100
# Once work starts the estimate is locked (workspace admins can still correct it)
LOCKED_STATE_GROUPS = (
    StateGroup.STARTED.value,
    StateGroup.ON_HOLD.value,
    StateGroup.COMPLETED.value,
    StateGroup.CANCELLED.value,
)

TEMPLATES = {
    "t_shirt_sizes": {"title": "T-Shirt Sizes", "type": "categories", "names": ["XS", "S", "M", "L", "XL", "XXL"]},
    "easy_to_hard": {
        "title": "Easy to hard",
        "type": "categories",
        "names": ["Very Easy", "Easy", "Medium", "Hard", "Very Hard", "Extreme"],
    },
    "fibonacci": {"title": "Fibonacci", "type": "points", "names": ["1", "2", "3", "5", "8", "13"]},
    "linear": {"title": "Linear", "type": "points", "names": ["1", "2", "3", "4", "5", "6"]},
    "squares": {"title": "Squares", "type": "points", "names": ["1", "4", "9", "16", "25", "36"]},
    "custom": {"title": "Custom", "type": None, "names": None},
}


def default_levels(template=DEFAULT_TEMPLATE):
    names = TEMPLATES[template]["names"]
    return [{"key": index + 1, "name": name, "description": ""} for index, name in enumerate(names)]


# ---------------------------------------------------------------------------------------------------------
# Reading the scale


def get_scale(workspace_id):
    """The workspace's scale, created with the defaults the first time it is needed."""
    scale = WorkspaceEstimateScale.objects.filter(workspace_id=workspace_id).first()
    if scale is None:
        try:
            with transaction.atomic():
                scale = WorkspaceEstimateScale.objects.create(
                    workspace_id=workspace_id,
                    type=TEMPLATES[DEFAULT_TEMPLATE]["type"],
                    template=DEFAULT_TEMPLATE,
                    levels=default_levels(),
                )
        except IntegrityError:
            scale = WorkspaceEstimateScale.objects.get(workspace_id=workspace_id)
    if not EstimateScalePoints.objects.filter(workspace_id=workspace_id).exists():
        try:
            with transaction.atomic():
                EstimateScalePoints.objects.create(
                    workspace_id=workspace_id, effective_from=BASELINE_DATE, points=DEFAULT_POINTS
                )
        except IntegrityError:
            pass
    return scale


def points_versions(workspace_id):
    """[(effective_from, points)] oldest first; never empty."""
    versions = [
        (row.effective_from, [float(value) for value in row.points])
        for row in EstimateScalePoints.objects.filter(workspace_id=workspace_id).order_by("effective_from")
    ]
    return versions or [(BASELINE_DATE, [float(value) for value in DEFAULT_POINTS])]


def points_on(versions, day):
    """The points in effect on `day`: the latest version starting on or before it."""
    chosen = versions[0][1]
    for effective_from, points in versions:
        if effective_from <= day:
            chosen = points
    return chosen


def current_points(workspace_id):
    return points_on(points_versions(workspace_id), timezone.localdate())


def level_points(points, key):
    """The points of the level at position `key` (1-6); 0 for anything outside the scale."""
    if key is None or not 1 <= int(key) <= len(points):
        return 0.0
    return float(points[int(key) - 1])


def percentage(points, key):
    """A level's share of the hardest level, as a whole percentage."""
    top = max(points) if points else 0
    return round(level_points(points, key) / top * 100) if top else 0


def workspace_id_for_slug(slug):
    from plane.db.models import Workspace

    return Workspace.objects.filter(slug=slug).values_list("id", flat=True).first()


def points_value(slug, prefix=""):
    """
    A query expression for a work item's KPI points by its level, for charts that add estimates up.
    Work items without an estimate stay NULL, so sums skip them as before.
    """
    points = current_points(workspace_id_for_slug(slug))
    field = f"{prefix}estimate_point__key"
    return Case(
        *[When(**{field: index + 1}, then=Value(float(value))) for index, value in enumerate(points)],
        default=Value(None),
        output_field=FloatField(),
    )


def serialize_scale(scale, versions=None):
    versions = versions or points_versions(scale.workspace_id)
    today_points = points_on(versions, timezone.localdate())
    return {
        "type": scale.type,
        "template": scale.template,
        "levels": [
            {
                **level,
                "kpi_points": level_points(today_points, level["key"]),
                "kpi_percentage": percentage(today_points, level["key"]),
            }
            for level in scale.levels
        ],
        "points_versions": [
            {"effective_from": effective_from.isoformat(), "points": points} for effective_from, points in versions
        ],
        "templates": [
            {"key": key, "title": value["title"], "type": value["type"], "names": value["names"]}
            for key, value in TEMPLATES.items()
        ],
    }


# ---------------------------------------------------------------------------------------------------------
# Validating changes


def clean_scale(data):
    """(type, template, levels) from a request, or raises ValueError with a message for the admin."""
    template = data.get("template")
    if template not in TEMPLATES:
        raise ValueError("Choose one of the templates.")
    scale_type = TEMPLATES[template]["type"] or data.get("type")
    if scale_type not in ("points", "categories"):
        raise ValueError("The estimate system must be Points or Categories.")
    raw_levels = data.get("levels")
    if not isinstance(raw_levels, list) or len(raw_levels) != LEVEL_COUNT:
        raise ValueError(f"The scale must have exactly {LEVEL_COUNT} levels.")
    levels = []
    for index, raw in enumerate(raw_levels):
        raw = raw if isinstance(raw, dict) else {}
        name = str(raw.get("name") or "").strip()
        description = str(raw.get("description") or "").strip()
        if not name:
            raise ValueError(f"Level {index + 1} needs a name.")
        if len(name) > MAX_NAME_LENGTH:
            raise ValueError(f"Level {index + 1}'s name can be at most {MAX_NAME_LENGTH} characters.")
        if len(description) > 255:
            raise ValueError(f"Level {index + 1}'s description can be at most 255 characters.")
        if scale_type == "points":
            try:
                number = Decimal(name)
            except InvalidOperation:
                number = None
            if number is None or not number.is_finite() or number <= 0:
                raise ValueError(f"Points scales need numbers: level {index + 1} is '{name}'.")
        levels.append({"key": index + 1, "name": name, "description": description})
    names = [level["name"].lower() for level in levels]
    if len(set(names)) != len(names):
        raise ValueError("Every level needs a different name.")
    return scale_type, template, levels


def clean_points(raw_points):
    """Six increasing numbers between 0 and 100 (one decimal at most), or raises ValueError."""
    if not isinstance(raw_points, list) or len(raw_points) != LEVEL_COUNT:
        raise ValueError(f"Give points for all {LEVEL_COUNT} levels.")
    points = []
    for index, raw in enumerate(raw_points):
        try:
            number = Decimal(str(raw))
        except InvalidOperation:
            raise ValueError(f"Level {index + 1}'s points must be a number.")
        if not number.is_finite() or number <= 0 or number > MAX_POINTS:
            raise ValueError(f"Level {index + 1}'s points must be above 0 and at most {MAX_POINTS}.")
        if number != number.quantize(Decimal("0.1")):
            raise ValueError(f"Level {index + 1}'s points can have one decimal at most.")
        points.append(float(number))
    if any(later <= earlier for earlier, later in zip(points, points[1:])):
        raise ValueError("Each level must be worth more points than the one before it.")
    return points


# ---------------------------------------------------------------------------------------------------------
# Keeping the projects in step


def sync_project_estimate(project, scale=None):
    """
    Give the project its copy of the workspace scale and make it the project's estimate. Work items on any other
    estimate of the project move to the level at the same position; the other estimates are retired.
    """
    scale = scale or get_scale(project.workspace_id)
    estimate = Estimate.objects.filter(project_id=project.id, is_workspace_scale=True).first()
    if estimate is None:
        # A user-made estimate may already use the name
        Estimate.objects.filter(project_id=project.id, name=MANAGED_ESTIMATE_NAME).update(
            name=f"{MANAGED_ESTIMATE_NAME} (old)"
        )
        estimate = Estimate.objects.create(
            name=MANAGED_ESTIMATE_NAME,
            project_id=project.id,
            workspace_id=project.workspace_id,
            type=scale.type,
            last_used=True,
            is_workspace_scale=True,
        )
    elif estimate.type != scale.type or not estimate.last_used:
        estimate.type = scale.type
        estimate.last_used = True
        estimate.save(update_fields=["type", "last_used", "updated_at"])

    existing = {point.key: point for point in EstimatePoint.objects.filter(estimate=estimate)}
    by_key = {}
    for level in scale.levels:
        point = existing.get(level["key"])
        if point is None:
            point = EstimatePoint.objects.create(
                estimate=estimate,
                key=level["key"],
                value=level["name"],
                description=level["description"],
                project_id=project.id,
                workspace_id=project.workspace_id,
            )
        elif point.value != level["name"] or point.description != level["description"]:
            point.value = level["name"]
            point.description = level["description"]
            point.save(update_fields=["value", "description", "updated_at"])
        by_key[level["key"]] = point
    # Points outside the six levels can't be picked any more
    stray = EstimatePoint.objects.filter(estimate=estimate).exclude(key__in=list(by_key))
    Issue.all_objects.filter(estimate_point__in=stray).update(estimate_point=by_key[LEVEL_COUNT])
    stray.update(deleted_at=timezone.now())

    retire_other_estimates(project, estimate, by_key)
    if project.estimate_id != estimate.id:
        Project.objects.filter(pk=project.id).update(estimate=estimate)
        project.estimate_id = estimate.id
    return estimate


def retire_other_estimates(project, estimate, by_key):
    others = Estimate.objects.filter(project_id=project.id).exclude(pk=estimate.id)
    if not others.exists():
        return
    old_points = EstimatePoint.all_objects.filter(estimate__in=others)
    for point in old_points:
        level = min(max(point.key, 1), LEVEL_COUNT)
        Issue.all_objects.filter(estimate_point=point).update(estimate_point=by_key[level])
    now = timezone.now()
    old_points.filter(deleted_at__isnull=True).update(deleted_at=now)
    others.update(deleted_at=now, last_used=False)


def sync_workspace(workspace_id, scale=None):
    scale = scale or get_scale(workspace_id)
    for project in Project.objects.filter(workspace_id=workspace_id):
        sync_project_estimate(project, scale)


def ensure_project_estimate(project):
    """Sync the project if it isn't on its workspace scale yet (projects created by importers, for example)."""
    if not Estimate.objects.filter(pk=project.estimate_id, is_workspace_scale=True).exists():
        sync_project_estimate(project)


# ---------------------------------------------------------------------------------------------------------
# Who may set a work item's estimate


def can_estimate(user, workspace_slug, project_id):
    """Workspace admins, project admins, project leads and teamspace leads."""
    from plane.utils.performance.access import is_project_lead_or_admin

    return is_project_lead_or_admin(user, workspace_slug, project_id)


def estimate_change_error(user, project_id, issue, new_point_id):
    """
    Why `user` may not set a work item's estimate to `new_point_id`, or None when they may. `issue` is None when
    the work item is being created. System changes (no user) are allowed.
    """
    from plane.utils.performance.access import is_workspace_admin

    old_point_id = issue.estimate_point_id if issue is not None else None
    if str(old_point_id or "") == str(new_point_id or ""):
        return None
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    project = Project.objects.filter(pk=project_id).values("workspace__slug").first()
    if project is None:
        return "Project not found."
    slug = project["workspace__slug"]
    if not can_estimate(user, slug, project_id):
        return "Only admins and leads can set a work item's estimate."
    if (
        issue is not None
        and issue.state_id
        and issue.state.group in LOCKED_STATE_GROUPS
        and not is_workspace_admin(user, slug)
    ):
        return "The estimate is locked once work starts. Ask a workspace admin to change it."
    return None


def check_estimate_point(attrs, instance, project_id):
    """Serializer check: refuse an estimate change the requesting user may not make."""
    from crum import get_current_user
    from rest_framework import serializers

    if "estimate_point" not in attrs:
        return
    point = attrs["estimate_point"]
    error = estimate_change_error(get_current_user(), project_id, instance, point.id if point else None)
    if error:
        raise serializers.ValidationError({"estimate_point": error})
