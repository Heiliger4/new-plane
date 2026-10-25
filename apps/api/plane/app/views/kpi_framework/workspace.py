# Django imports
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.bgtasks.kpi_framework_task import run_kpi_calculation
from plane.db.models import (
    KPICalculationRun,
    KPICalculationStatus,
    KPICalculationTrigger,
    KPIScoreSnapshot,
    KPITemplateVersion,
    KPIVersionStatus,
    ProjectTeam,
)
from plane.utils.kpi_framework.access import can_recalculate, can_view_all_scores
from plane.utils.kpi_framework.awards import employee_of_the_month
from plane.utils.kpi_framework.catalog import (
    resolve_template,
    workspace_templates,
)
from plane.utils.kpi_framework.constants import BUG_SEVERITIES, RATING_SCALE
from plane.utils.kpi_framework.dimensions import FORMULA_REGISTRY
from plane.utils.kpi_framework.engine import latest_run, month_bounds
from plane.utils.kpi_framework.lock import current_lock, release_lock
from plane.utils.kpi_framework.providers import PROVIDER_REGISTRY
from plane.utils.kpi_framework.runner import CalculationInProgress, start_run
from plane.utils.kpi_framework.versions import (
    VersionError,
    align_dimensions,
    enabled_total,
    enforce_version,
    ensure_versions,
    update_version,
)

from plane.utils.permissions.decorators import require_feature_permission
from plane.utils.permissions.access import has_permission
from plane.utils.permissions.registry import KPI_MANAGE_TEMPLATES

from .. import BaseAPIView
from ..performance.helpers import get_or_create_settings, get_workspace, parse_month


def serialize_version(template, version):
    dimensions = align_dimensions(template, version.dimensions)
    return {
        "id": str(version.id),
        "template_key": version.template_key,
        "version": version.version,
        "status": version.status,
        "enforced_date": version.enforced_date.isoformat() if version.enforced_date else None,
        "notes": version.notes,
        "dimensions": dimensions,
        "schedule_rules": version.schedule_rules,
        "total_weight": enabled_total(dimensions),
        "created_at": version.created_at,
        "updated_at": version.updated_at,
    }


def serialize_template(workspace_id, template, team_counts):
    if not template.is_configured:
        return {**template.describe(), "active_version_id": None, "teamspace_count": 0, "versions": []}
    versions = ensure_versions(workspace_id, template)
    active = next((version for version in versions if version.status == KPIVersionStatus.ACTIVE), None)
    return {
        **template.describe(),
        "active_version_id": str(active.id) if active else None,
        "teamspace_count": team_counts.get(template.key, 0),
        "versions": [serialize_version(template, version) for version in reversed(versions)],
    }


def serialize_run(run):
    if run is None:
        return None
    return {
        "id": str(run.id),
        "trigger": run.trigger,
        "status": run.status,
        "period_start": run.period_start.isoformat(),
        "period_end": run.period_end.isoformat(),
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "record_count": run.record_count,
        "error": run.error,
        "source_status": run.source_status,
    }


def snapshot_global_team(snapshot):
    """The workspace teamspace a score is grouped under (older snapshots only know it through their teamspace)."""
    return snapshot.global_team or (snapshot.team.global_team if snapshot.team else None)


def serialize_snapshot(snapshot):
    team = snapshot.team
    global_team = snapshot_global_team(snapshot)
    return {
        "id": str(snapshot.id),
        "member_id": str(snapshot.member_id),
        "team_id": str(snapshot.team_id) if snapshot.team_id else None,
        "team_name": team.name if team else None,
        "global_team_id": str(global_team.id) if global_team else None,
        "global_team_name": global_team.name if global_team else None,
        "project_id": str(snapshot.project_id) if snapshot.project_id else None,
        "template_key": snapshot.template_key,
        "version": snapshot.version,
        "overall_score": str(snapshot.overall_score),
        "is_best": snapshot.is_best,
        "is_lead": snapshot.is_lead,
        "dimensions": snapshot.dimensions,
        "lifecycle": snapshot.lifecycle,
        "warnings": snapshot.warnings,
    }


class KPITemplateEndpoint(BaseAPIView):
    """
    The templates a workspace can use (registered presets and its own) with their versions, the formula
    library and the shared reference scales.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        team_counts = {}
        for key in ProjectTeam.objects.filter(workspace=workspace).values_list("kpi_template_key", flat=True):
            team_counts[key] = team_counts.get(key, 0) + 1
        return Response(
            {
                "templates": [
                    serialize_template(workspace.id, template, team_counts)
                    for template in workspace_templates(workspace.id)
                ],
                "formulas": [formula.describe() for formula in FORMULA_REGISTRY.values()],
                "bug_severities": BUG_SEVERITIES,
                "rating_scale": RATING_SCALE,
                "data_sources": [provider.describe() for provider in PROVIDER_REGISTRY.values()],
                # Whether this user may change templates and global settings
                "is_admin": has_permission(request.user, KPI_MANAGE_TEMPLATES, workspace_slug=slug),
            },
            status=status.HTTP_200_OK,
        )


class KPITemplateVersionEndpoint(BaseAPIView):
    """Edit (branching active/historical versions into drafts), discard drafts, and enforce drafts."""

    def get_version(self, slug, template_key, version_id):
        workspace = get_workspace(slug)
        template = resolve_template(workspace.id, template_key)
        if template is None or not template.is_configured:
            return workspace, None, [], None
        versions = ensure_versions(workspace.id, template)
        version = get_object_or_404(KPITemplateVersion, pk=version_id, workspace=workspace, template_key=template_key)
        return workspace, template, versions, version

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(KPI_MANAGE_TEMPLATES)
    def patch(self, request, slug, template_key, version_id):
        _, template, versions, version = self.get_version(slug, template_key, version_id)
        if template is None:
            return Response({"error": "Unknown KPI template."}, status=status.HTTP_404_NOT_FOUND)
        try:
            updated, branched = update_version(template, versions, version, request.data)
        except VersionError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "version": serialize_version(template, updated),
                "branched": branched,
                "rebalanced": getattr(updated, "rebalanced", False),
            },
            status=status.HTTP_201_CREATED if branched else status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(KPI_MANAGE_TEMPLATES)
    def post(self, request, slug, template_key, version_id):
        """Enforce a draft: it becomes the active version, the previous active one is archived."""
        _, template, versions, version = self.get_version(slug, template_key, version_id)
        if template is None:
            return Response({"error": "Unknown KPI template."}, status=status.HTTP_404_NOT_FOUND)
        try:
            enforce_version(versions, version)
        except VersionError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serialize_version(template, version), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(KPI_MANAGE_TEMPLATES)
    def delete(self, request, slug, template_key, version_id):
        _, template, _, version = self.get_version(slug, template_key, version_id)
        if template is None:
            return Response({"error": "Unknown KPI template."}, status=status.HTTP_404_NOT_FOUND)
        if version.status != KPIVersionStatus.DRAFT:
            return Response(
                {"error": "Only draft versions can be discarded; enforced versions are kept for history."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        version.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class KPICalculationEndpoint(BaseAPIView):
    """The calculation lock and last run (GET), and a manual recalculation (POST)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        period_start, _ = month_bounds(parse_month(request.GET.get("month")))
        last = KPICalculationRun.objects.filter(workspace=workspace).order_by("-started_at").first()
        return Response(
            {
                "lock": current_lock(workspace.id),
                "last_run": serialize_run(last),
                "last_successful_run": serialize_run(latest_run(workspace.id, period_start)),
                "can_recalculate": can_recalculate(request.user, slug),
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        if not can_recalculate(request.user, slug):
            return Response(
                {"error": "Your role doesn't allow recalculating KPI scores."},
                status=status.HTTP_403_FORBIDDEN,
            )
        workspace = get_workspace(slug)
        period_day = parse_month(request.data.get("month"))
        if period_day > timezone.localdate():
            return Response({"error": "A future month cannot be calculated."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            run, payload = start_run(workspace.id, KPICalculationTrigger.MANUAL, period_day, user=request.user)
        except CalculationInProgress:
            lock = current_lock(workspace.id) or {}
            message = (
                "KPI calculation already in progress via scheduled job. Please wait."
                if lock.get("trigger_type") == KPICalculationTrigger.SCHEDULED
                else "Another calculation is in progress. Please try again in a few minutes."
            )
            return Response({"error": message, "lock": lock}, status=status.HTTP_409_CONFLICT)
        try:
            run_kpi_calculation.delay(str(run.id), payload)
        except Exception as error:
            run.status = KPICalculationStatus.FAILED
            run.finished_at = timezone.now()
            run.error = f"The calculation could not be queued: {error}"[:2000]
            run.save(update_fields=["status", "finished_at", "error", "updated_at"])
            release_lock(workspace.id, payload)
            return Response(
                {"error": "The calculation could not be started."}, status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        return Response(serialize_run(run), status=status.HTTP_202_ACCEPTED)


class KPILeaderboardEndpoint(BaseAPIView):
    """
    Members ranked by KPI score for a month, from the latest successful calculation. Without a teamspace
    filter each member appears once with their best teamspace score. Members who are not an admin,
    lead or director only see their own rows.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        period_start, _ = month_bounds(parse_month(request.GET.get("month")))
        run = latest_run(workspace.id, period_start)
        view_all = can_view_all_scores(request.user, slug)
        if run is None:
            return Response(
                {"run": None, "rows": [], "teams": [], "can_view_all": view_all, "teamspace_scores": []},
                status=status.HTTP_200_OK,
            )

        snapshots = KPIScoreSnapshot.objects.filter(run=run).select_related("team", "team__global_team", "global_team")
        team_id = request.GET.get("team_id")
        template_key = request.GET.get("template")
        global_team_id = request.GET.get("global_team_id")
        if team_id:
            snapshots = snapshots.filter(team_id=team_id)
        if global_team_id:
            snapshots = snapshots.filter(Q(global_team_id=global_team_id) | Q(team__global_team_id=global_team_id))
        if template_key:
            snapshots = snapshots.filter(template_key=template_key)
        if not view_all:
            snapshots = snapshots.filter(member=request.user)

        # Without a teamspace filter a member ranks once, with their best matching teamspace score
        rows = []
        seen = set()
        for snapshot in snapshots.order_by("-overall_score", "member_id"):
            if not team_id and snapshot.member_id in seen:
                continue
            seen.add(snapshot.member_id)
            rows.append(serialize_snapshot(snapshot))
        # Every teamspace a ranked member belongs to in this run, for the "Projects" column
        teams_by_member = {}
        for member_id, name in KPIScoreSnapshot.objects.filter(
            run=run, member_id__in=[row["member_id"] for row in rows]
        ).values_list("member_id", "team__name"):
            teams_by_member.setdefault(str(member_id), []).append(name)
        for rank, row in enumerate(rows, start=1):
            row["rank"] = rank
            row["team_names"] = sorted(filter(None, teams_by_member.get(row["member_id"], [])))
        # Teamspace scores: each member counts once, with their best score, in the workspace teamspace that score is
        # grouped under; a teamspace's score is the sum of its members' scores divided by how many there are
        best_by_member = {}
        for snapshot in (
            KPIScoreSnapshot.objects.filter(run=run)
            .select_related("team", "team__global_team", "global_team")
            .order_by("-overall_score", "member_id")
        ):
            best_by_member.setdefault(snapshot.member_id, snapshot)
        totals = {}
        for snapshot in best_by_member.values():
            global_team = snapshot_global_team(snapshot)
            if global_team is None:
                continue
            entry = totals.setdefault(global_team.id, {"name": global_team.name, "sum": 0, "count": 0})
            entry["sum"] += snapshot.overall_score
            entry["count"] += 1
        teamspace_scores = sorted(
            (
                {
                    "global_team_id": str(global_team_id),
                    "name": entry["name"],
                    "score": str(round(entry["sum"] / entry["count"], 2)),
                    "members": entry["count"],
                }
                for global_team_id, entry in totals.items()
            ),
            key=lambda item: -float(item["score"]),
        )
        for rank, item in enumerate(teamspace_scores, start=1):
            item["rank"] = rank

        # The teamspaces scored in this run, for the teamspace filter
        teams = [
            {"id": str(team_id), "name": name, "template_key": key, "global_team_id": str(gid) if gid else None}
            for team_id, name, key, gid in KPIScoreSnapshot.objects.filter(run=run, team__isnull=False)
            .values_list("team_id", "team__name", "template_key", "team__global_team_id")
            .distinct()
            .order_by("team__name", "team_id")
        ]
        return Response(
            {
                "run": serialize_run(run),
                "rows": rows,
                "teams": teams,
                "can_view_all": view_all,
                "teamspace_scores": teamspace_scores,
                # the "Leaderboard size" setting: how many rows are shown before "Show all"
                "size": get_or_create_settings(workspace).leaderboard_size,
            },
            status=status.HTTP_200_OK,
        )


class KPIScorecardEndpoint(BaseAPIView):
    """Every teamspace score of one member for a month, for the scorecard's project selector."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, member_id):
        workspace = get_workspace(slug)
        if str(member_id) != str(request.user.id) and not can_view_all_scores(request.user, slug):
            return Response({"error": "You can only see your own scorecard."}, status=status.HTTP_403_FORBIDDEN)
        period_start, _ = month_bounds(parse_month(request.GET.get("month")))
        run = latest_run(workspace.id, period_start)
        if run is None:
            return Response({"run": None, "snapshots": []}, status=status.HTTP_200_OK)
        snapshots = (
            KPIScoreSnapshot.objects.filter(run=run, member_id=member_id)
            .select_related("team")
            .order_by("-overall_score")
        )
        return Response(
            {"run": serialize_run(run), "snapshots": [serialize_snapshot(snapshot) for snapshot in snapshots]},
            status=status.HTTP_200_OK,
        )


def serialize_award_row(snapshot, show_score):
    lifecycle = snapshot.lifecycle or {}
    return {
        "member_id": str(snapshot.member_id),
        "project_id": str(snapshot.project_id) if snapshot.project_id else None,
        "project_name": snapshot.team.project.name if snapshot.team else None,
        "score": str(snapshot.overall_score) if show_score else None,
        "completed_count": lifecycle.get("completed_count", 0),
        "on_time_count": lifecycle.get("on_time_count", 0),
        "difficulty_points": lifecycle.get("difficulty_points", 0),
    }


class KPIEmployeeOfTheMonthEndpoint(BaseAPIView):
    """
    One Employee of the Month per global teamspace, with each team's live top five for this month. Everyone in
    the workspace sees who won and who leads; scores are only shown to people who may see everyone's scores.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        month = parse_month(request.GET.get("month")) if request.GET.get("month") else None
        # how many people each team's live list shows: the "Leaderboard size" setting
        size = get_or_create_settings(workspace).leaderboard_size
        period_start, is_provisional, winners = employee_of_the_month(
            workspace.id, timezone.localdate(), month, leaders_limit=size
        )
        view_all = can_view_all_scores(request.user, slug)

        def row(snapshot):
            return serialize_award_row(snapshot, view_all or snapshot.member_id == request.user.id)

        results = [
            {
                "global_team": {"id": str(entry["global_team"].id), "name": entry["global_team"].name},
                "ranked": entry["ranked"],
                "winner": row(entry["winner"]) if entry["winner"] else None,
                "leaders": [row(snapshot) for snapshot in entry["leaders"]],
            }
            for entry in winners
        ]
        return Response(
            {
                "period_start": period_start.isoformat(),
                "is_provisional": is_provisional,
                "month": month_bounds(timezone.localdate())[0].isoformat(),
                "results": results,
            },
            status=status.HTTP_200_OK,
        )
