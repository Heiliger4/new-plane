"""
The KPI calculation engine. A run scores every member of every teamspace in a workspace for one
month, with the template the teamspace selected, and stores a snapshot per (member, teamspace).
A member in several teamspaces is scored independently in each; the best score is the one that ranks.
"""

# Python imports
import calendar
from collections import defaultdict
from types import SimpleNamespace
from datetime import date, datetime, time
from decimal import Decimal

# Django imports
from django.db import transaction
from django.utils import timezone

# Module imports
from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    KPICalculationRun,
    KPICalculationStatus,
    KPIMemberRating,
    KPIScoreSnapshot,
    ProjectTeam,
    ProjectTeamMember,
    User,
    WorkspaceMember,
)
from plane.db.models.state import StateGroup
from plane.utils.estimate_scale import get_scale, level_points, points_on, points_versions
from plane.utils.performance.scoring import bug_issues, get_bug_label_names

from .calendar import schedule_variance_days
from .catalog import resolve_template_or_default
from .dimensions import FORMULA_REGISTRY, DataSource, ScoringContext, quantize
from .providers import PROVIDER_REGISTRY, SourceStatus
from .versions import active_version, align_dimensions, ensure_versions, rating_dimensions, resolve_version

# Worse statuses win when a source answered differently for different members
STATUS_RANK = {SourceStatus.LIVE: 0, SourceStatus.CACHED: 1, SourceStatus.MOCK: 2, SourceStatus.FALLBACK: 3}


def month_bounds(day):
    start = date(day.year, day.month, 1)
    return start, date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def end_of_day(day):
    return timezone.make_aware(datetime.combine(day, time.max))


def scoring_teams(workspace_id):
    return list(
        ProjectTeam.objects.filter(
            workspace_id=workspace_id,
            project__archived_at__isnull=True,
            project__deleted_at__isnull=True,
            project__teamspace_view=True,
        ).select_related("project", "global_team")
    )


def latest_ratings(team_ids, as_of):
    """(team_id, ratee_id, dimension_key) -> the latest rating given on or before `as_of`."""
    ratings = (
        KPIMemberRating.objects.filter(team_id__in=team_ids, rated_at__lte=as_of)
        .order_by("team_id", "ratee_id", "dimension_key", "-rated_at")
        .distinct("team_id", "ratee_id", "dimension_key")
    )
    return {(str(rating.team_id), str(rating.ratee_id), rating.dimension_key): rating for rating in ratings}


def completed_work_items(team, member_id, start, end):
    # a project teamspace counts its project's work; the workspace-wide scope (people in no project teamspace)
    # counts all their work in the workspace
    scope = {"project_id": team.project_id} if team.project_id else {"workspace_id": team.workspace_id}
    return list(
        Issue.objects.filter(
            **scope,
            is_draft=False,
            state__group=StateGroup.COMPLETED.value,
            completed_at__date__gte=start,
            completed_at__date__lte=end,
            issue_assignee__assignee_id=member_id,
            issue_assignee__deleted_at__isnull=True,
        )
        .distinct()
        .values(
            "id",
            "name",
            "sequence_id",
            "project__identifier",
            "start_date",
            "target_date",
            "completed_at",
            "created_at",
            "estimate_point__key",
            "estimate_point__value",
        )
    )


def work_item_points(item, level, assigned, version, base):
    """
    Base points from the work item's estimate level (level 1 when it has none), plus the early bonus or minus
    the late penalty in working days.
    """
    rules = version.schedule_rules if version else {}
    rate = Decimal(str(rules.get("day_cost_rate", 0)))
    base = Decimal(str(base))
    completed = timezone.localdate(item["completed_at"]) if item["completed_at"] else None
    variance = schedule_variance_days(item["target_date"], completed)
    bonus = Decimal(variance) * rate if variance > 0 and rules.get("bonus_active") else Decimal(0)
    penalty = Decimal(-variance) * rate if variance < 0 and rules.get("penalty_active") else Decimal(0)
    net = max(Decimal(0), base + bonus - penalty)
    return {
        "id": str(item["id"]),
        "name": item["name"],
        "identifier": f"{item['project__identifier']}-{item['sequence_id']}",
        "estimate_level": level["key"],
        "estimate_name": level["name"],
        "estimate_assigned": assigned,
        "start_date": item["start_date"].isoformat() if item["start_date"] else None,
        "target_date": item["target_date"].isoformat() if item["target_date"] else None,
        "completed_date": completed.isoformat() if completed else None,
        "variance_days": variance,
        "base_points": float(base),
        "bonus_points": float(bonus),
        "penalty_points": float(penalty),
        "net_points": float(net),
        "version": version.version if version else None,
    }


def estimate_scale(workspace_id):
    """The workspace estimate scale the engine scores with: its levels and the dated KPI points."""
    scale = get_scale(workspace_id)
    return SimpleNamespace(
        levels={level["key"]: level for level in scale.levels}, versions=points_versions(workspace_id)
    )


def score_member(template, versions, team, member_id, ratings, external, period_start, period_end, scale):
    """Score one member in one teamspace. Returns the snapshot fields."""
    version = active_version(versions)
    lowest = scale.levels[min(scale.levels)]
    items = completed_work_items(team, member_id, period_start, period_end)
    work_items = []
    for item in items:
        key = item["estimate_point__key"]
        assigned = key in scale.levels
        level = {"key": key, "name": item["estimate_point__value"] or scale.levels[key]["name"]} if assigned else lowest
        start_day = item["start_date"] or timezone.localdate(item["created_at"])
        base = level_points(points_on(scale.versions, start_day), level["key"])
        work_items.append(work_item_points(item, level, assigned, resolve_version(versions, start_day), base))

    rated = rating_dimensions(template, version)

    context = ScoringContext(
        member_id=str(member_id),
        team_id=str(team.id),
        period_start=period_start,
        period_end=period_end,
        work_items=work_items,
        ratings={item["key"]: ratings.get((str(team.id), str(member_id), item["key"])) for item in rated},
        external=external,
    )

    dimensions = []
    overall = Decimal(0)
    for config in align_dimensions(template, version.dimensions):
        formula = FORMULA_REGISTRY[config["formula"]]
        result = formula.score(context, config)
        weighted = result.score * Decimal(config["weight"]) / 100 if config["enabled"] else Decimal(0)
        overall += weighted
        dimensions.append(
            {
                "key": config["key"],
                "formula": formula.key,
                "label": config["label"],
                "source": formula.source,
                "weight": config["weight"],
                "enabled": config["enabled"],
                "score": str(result.score),
                "weighted_score": str(quantize(weighted)),
                "has_data": result.has_data,
                "inputs": result.inputs,
            }
        )

    unestimated = sum(1 for item in work_items if not item["estimate_assigned"])
    warnings = []
    if unestimated:
        warnings.append(
            f"{unestimated} completed work item(s) have no estimate and were scored as {lowest['name']}, "
            "the easiest level."
        )
    for item in rated:
        if context.ratings.get(item["key"]) is None:
            warnings.append(f"No {item['label']} rating yet; the default was used.")

    testing = next((item for item in dimensions if item["formula"] == "testing"), None)
    lifecycle = {
        "difficulty_points": float(sum(Decimal(str(item["base_points"])) for item in work_items)),
        "time_points": float(
            sum(Decimal(str(item["bonus_points"])) - Decimal(str(item["penalty_points"])) for item in work_items)
        ),
        "completed_count": len(work_items),
        "on_time_count": sum(1 for item in work_items if item["variance_days"] >= 0),
        "total_points": float(sum(Decimal(str(item["net_points"])) for item in work_items)),
        "bug_deduction": testing["inputs"].get("deduction", 0) if testing else 0,
        "unestimated_count": unestimated,
        "work_items": work_items,
    }
    return {
        "template_key": template.key,
        "version": version.version,
        "overall_score": quantize(overall),
        "dimensions": dimensions,
        "lifecycle": lifecycle,
        "warnings": warnings,
    }


def fetch_external(members, sources, period_start, period_end, source_status):
    """member_id -> {source: records}; folds each source's worst status into `source_status`."""
    data = defaultdict(dict)
    for member in members:
        for source in sources:
            provider = PROVIDER_REGISTRY.get(source)
            if provider is None:
                continue
            records, status = provider.fetch(member, period_start, period_end)
            data[str(member["id"])][source] = records
            if STATUS_RANK.get(status, 0) >= STATUS_RANK.get(source_status.get(source), -1):
                source_status[source] = status
    return data


def calculate_workspace(run):
    """
    Score the workspace's members who belong to a teamspace (not admins, the C-Suite or guests) for the run's period and
    store the snapshots on the run: each project teamspace member in that teamspace, and every other member of a
    workspace teamspace (e.g. Frontend) across all their work in the workspace, with that teamspace's template.
    Every snapshot is grouped under a workspace teamspace (global team).
    """
    workspace_id = run.workspace_id
    period_start, period_end = run.period_start, run.period_end
    teams = scoring_teams(workspace_id)

    templates = {}
    versions_by_template = {}
    for team in teams:
        template = resolve_template_or_default(workspace_id, team.kpi_template_key)
        templates[team.id] = template
        if template.key not in versions_by_template:
            versions_by_template[template.key] = ensure_versions(workspace_id, template)

    members_by_team = defaultdict(list)
    for team_id, member_id in ProjectTeamMember.objects.filter(team_id__in=[team.id for team in teams]).values_list(
        "team_id", "member_id"
    ):
        members_by_team[team_id].append(member_id)
    # only members are scored: admins (the C-Suite included) and guests are left out, in teamspaces too
    scorable = set(
        WorkspaceMember.objects.filter(
            workspace_id=workspace_id, is_active=True, role=15, member__is_bot=False
        ).values_list("member_id", flat=True)
    )
    for team_id in list(members_by_team):
        members_by_team[team_id] = [member_id for member_id in members_by_team[team_id] if member_id in scorable]
    in_teamspaces = {member_id for ids in members_by_team.values() for member_id in ids}

    # everyone else who works in the workspace (not guests or bots): scored across the whole workspace, grouped under
    # their workspace teamspace (the first one they belong to, else the default one)
    team_of = {}
    for member_id, global_team_id in (
        GlobalTeamMember.objects.filter(workspace_id=workspace_id, team__deleted_at__isnull=True)
        .order_by("team__sort_order", "created_at")
        .values_list("member_id", "team_id")
    ):
        team_of.setdefault(member_id, global_team_id)
    global_teams = {team.id: team for team in GlobalTeam.objects.filter(workspace_id=workspace_id)}
    # members of a workspace teamspace (e.g. Frontend) who aren't in one of its project teamspaces; members in no
    # teamspace at all are not scored
    workspace_people = [
        member_id
        for member_id in scorable
        if member_id not in in_teamspaces and global_teams.get(team_of.get(member_id)) is not None
    ]
    people_team = {member_id: global_teams[team_of[member_id]] for member_id in workspace_people}
    people_template = {}
    for member_id, global_team in people_team.items():
        template = resolve_template_or_default(workspace_id, global_team.kpi_template_key if global_team else None)
        people_template[member_id] = template
        templates[f"person:{member_id}"] = template
        if template.key not in versions_by_template:
            versions_by_template[template.key] = ensure_versions(workspace_id, template)

    member_ids = in_teamspaces | set(workspace_people)
    members = list(
        User.objects.filter(id__in=member_ids, is_bot=False, is_active=True).values("id", "email", "display_name")
    )
    active_member_ids = {member["id"] for member in members}

    # Only call the external systems that an enabled dimension of a template in use needs
    sources = set()
    templates_by_key = {template.key: template for template in templates.values()}
    for key, versions in versions_by_template.items():
        version = active_version(versions)
        for config in align_dimensions(templates_by_key[key], version.dimensions if version else []):
            source = FORMULA_REGISTRY[config["formula"]].source
            if config["enabled"] and source in PROVIDER_REGISTRY:
                sources.add(source)

    source_status = {}
    external = fetch_external(members, sorted(sources), period_start, period_end, source_status)
    ratings = latest_ratings([team.id for team in teams], end_of_day(period_end))
    bug_labels = get_bug_label_names(workspace_id)
    scale = estimate_scale(workspace_id)

    leads_by_team = defaultdict(set)
    for team_id, user_id in ProjectTeam.leads.through.objects.filter(
        projectteam_id__in=[team.id for team in teams]
    ).values_list("projectteam_id", "user_id"):
        leads_by_team[team_id].add(user_id)

    snapshots = []
    for team in teams:
        template = templates[team.id]
        versions = versions_by_template[template.key]
        for member_id in members_by_team.get(team.id, []):
            if member_id not in active_member_ids:
                continue
            result = score_member(
                template,
                versions,
                team,
                member_id,
                ratings,
                external.get(str(member_id), {}),
                period_start,
                period_end,
                scale,
            )
            qa_bugs = (
                bug_issues(workspace_id, member_id, period_start, period_end, bug_labels)
                .filter(project_id=team.project_id)
                .count()
            )
            prod_bugs = len(external.get(str(member_id), {}).get(DataSource.ISSUE_TRACKER, []))
            result["lifecycle"]["qa_bugs"] = qa_bugs
            result["lifecycle"]["prod_bugs"] = prod_bugs
            snapshots.append(
                KPIScoreSnapshot(
                    workspace_id=workspace_id,
                    project_id=team.project_id,
                    run=run,
                    team=team,
                    global_team_id=team.global_team_id,
                    member_id=member_id,
                    period_start=period_start,
                    is_lead=member_id in leads_by_team[team.id],
                    **result,
                )
            )

    workspace_scope = SimpleNamespace(id=None, project_id=None, workspace_id=workspace_id, lead_id=None)
    for member_id in workspace_people:
        if member_id not in active_member_ids:
            continue
        template = people_template[member_id]
        result = score_member(
            template,
            versions_by_template[template.key],
            workspace_scope,
            member_id,
            ratings,
            external.get(str(member_id), {}),
            period_start,
            period_end,
            scale,
        )
        result["lifecycle"]["qa_bugs"] = bug_issues(
            workspace_id, member_id, period_start, period_end, bug_labels
        ).count()
        result["lifecycle"]["prod_bugs"] = len(external.get(str(member_id), {}).get(DataSource.ISSUE_TRACKER, []))
        global_team = people_team.get(member_id)
        snapshots.append(
            KPIScoreSnapshot(
                workspace_id=workspace_id,
                project_id=None,
                run=run,
                team=None,
                global_team_id=global_team.id if global_team else None,
                member_id=member_id,
                period_start=period_start,
                is_lead=False,
                **result,
            )
        )

    best = {}
    for snapshot in snapshots:
        current = best.get(snapshot.member_id)
        if current is None or snapshot.overall_score > current.overall_score:
            best[snapshot.member_id] = snapshot
    for snapshot in best.values():
        snapshot.is_best = True

    with transaction.atomic():
        KPIScoreSnapshot.objects.bulk_create(snapshots, batch_size=500)
        run.status = KPICalculationStatus.SUCCEEDED
        run.finished_at = timezone.now()
        run.record_count = len(snapshots)
        run.source_status = source_status
        run.save(update_fields=["status", "finished_at", "record_count", "source_status", "updated_at"])
    return run


def latest_run(workspace_id, period_start):
    return (
        KPICalculationRun.objects.filter(
            workspace_id=workspace_id, period_start=period_start, status=KPICalculationStatus.SUCCEEDED
        )
        .order_by("-finished_at")
        .first()
    )
