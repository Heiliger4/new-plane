# Python imports
from datetime import timedelta

# Django imports
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import KPIMemberRating, ProjectMember, ProjectTeam, ProjectTeamMember
from plane.utils.kpi_framework.access import evaluator_role, rateable_member_ids
from plane.utils.kpi_framework.catalog import resolve_template_or_default
from plane.utils.kpi_framework.constants import RATING_CADENCE_DAYS, RATING_SCALE
from plane.utils.kpi_framework.dimensions import FORMULA_REGISTRY
from plane.utils.kpi_framework.versions import active_version, ensure_versions, rating_dimensions
from plane.utils.performance.access import is_workspace_admin

from .. import BaseAPIView


def get_team_for_rating(user, slug, project_id, team_id):
    """The teamspace, if the user may open its KPI panel: project members, its directors, or workspace admins."""
    team = get_object_or_404(
        ProjectTeam.objects.select_related("project"),
        pk=team_id,
        project_id=project_id,
        workspace__slug=slug,
        project__archived_at__isnull=True,
    )
    allowed = (
        team.directors.filter(pk=user.pk).exists()
        or is_workspace_admin(user, slug)
        or ProjectMember.objects.filter(
            project_id=project_id, member=user, is_active=True, role__gte=ROLE.MEMBER.value
        ).exists()
    )
    return team if allowed else None


def team_rating_dimensions(team):
    """The template a teamspace uses and the rating dimensions of its active version."""
    template = resolve_template_or_default(team.workspace_id, team.kpi_template_key)
    version = active_version(ensure_versions(team.workspace_id, template))
    return template, rating_dimensions(template, version)


def rating_in_cycle(rating, now=None):
    """
    A teamspace can have several leads and several directors: the first rating of a person in each cycle is the one
    that counts. Once someone (a lead rating a member, a director rating a lead) has rated them on a dimension, that
    rating stands until its next rating is due.
    """
    now = now or timezone.now()
    return rating is not None and rating.rated_at > now - timedelta(days=RATING_CADENCE_DAYS)


def rating_panel(user, slug, team):
    template, dimensions = team_rating_dimensions(team)
    dimension_keys = [dimension["key"] for dimension in dimensions]
    member_ids = list(ProjectTeamMember.objects.filter(team=team).values_list("member_id", flat=True))
    rateable = set(rateable_member_ids(user, team, member_ids))
    role = evaluator_role(user, team)
    lead_ids = set(team.leads.values_list("id", flat=True))
    # Ratings are visible to the people who give them and to workspace admins; members see their own
    sees_all = role is not None or is_workspace_admin(user, slug)

    latest = {}
    for rating in (
        KPIMemberRating.objects.filter(team=team, dimension_key__in=dimension_keys)
        .order_by("ratee_id", "dimension_key", "-rated_at")
        .distinct("ratee_id", "dimension_key")
    ):
        latest[(rating.ratee_id, rating.dimension_key)] = rating

    members = []
    for member_id in member_ids:
        if not sees_all and member_id != user.id:
            continue
        ratings = {}
        for key in dimension_keys:
            rating = latest.get((member_id, key))
            cadence = RATING_CADENCE_DAYS
            ratings[key] = (
                {
                    "score": rating.score,
                    "rated_at": rating.rated_at,
                    "rated_by": str(rating.rater_id) if rating.rater_id else None,
                    "next_due": (rating.rated_at + timedelta(days=cadence)).date().isoformat(),
                    # the first rating of a cycle stands: nobody can change it until next_due
                    "locked": rating_in_cycle(rating),
                }
                if rating
                else None
            )
        members.append(
            {
                "member_id": str(member_id),
                "is_lead": member_id in lead_ids,
                "can_rate": member_id in rateable,
                "ratings": ratings,
            }
        )
    members.sort(key=lambda item: (not item["can_rate"], not item["is_lead"]))
    return {
        "team_id": str(team.id),
        "template": {"key": template.key, "name": template.name},
        "evaluator_role": role,
        "lead_id": str(team.lead_id) if team.lead_id else None,
        "lead_ids": sorted(str(lead_id) for lead_id in lead_ids),
        "director_ids": sorted(str(director_id) for director_id in team.directors.values_list("id", flat=True)),
        "rating_dimensions": [
            {
                "key": dimension["key"],
                "formula": dimension["formula"],
                "label": dimension["label"],
                "description": dimension["description"],
                "cadence_days": RATING_CADENCE_DAYS,
                "default_rating": FORMULA_REGISTRY[dimension["formula"]].default_rating,
            }
            for dimension in dimensions
        ],
        "rating_scale": RATING_SCALE,
        "members": members,
    }


class KPITeamRatingEndpoint(BaseAPIView):
    """The teamspace rating panel: leads rate their members, directors rate the lead."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id, team_id):
        team = get_team_for_rating(request.user, slug, project_id, team_id)
        if team is None:
            return Response({"error": "You cannot see this teamspace."}, status=status.HTTP_403_FORBIDDEN)
        return Response(rating_panel(request.user, slug, team), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, project_id, team_id):
        team = get_team_for_rating(request.user, slug, project_id, team_id)
        if team is None:
            return Response({"error": "You cannot see this teamspace."}, status=status.HTTP_403_FORBIDDEN)
        if evaluator_role(request.user, team) is None:
            return Response(
                {"error": "Only the teamspace lead or one of its directors can submit ratings."},
                status=status.HTTP_403_FORBIDDEN,
            )

        _, dimensions = team_rating_dimensions(team)
        dimension_keys = {dimension["key"] for dimension in dimensions}
        member_ids = list(ProjectTeamMember.objects.filter(team=team).values_list("member_id", flat=True))
        rateable = {str(member_id) for member_id in rateable_member_ids(request.user, team, member_ids)}

        items = request.data.get("ratings")
        if not isinstance(items, list) or not items:
            return Response({"error": "Select at least one rating to save."}, status=status.HTTP_400_BAD_REQUEST)
        cleaned = {}
        for item in items:
            if not isinstance(item, dict):
                return Response({"error": "Each rating must be an object."}, status=status.HTTP_400_BAD_REQUEST)
            member_id = str(item.get("member_id", ""))
            key = item.get("dimension_key")
            score = item.get("score")
            if member_id not in rateable:
                return Response(
                    {"error": "You can only rate the people you evaluate in this teamspace."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if key not in dimension_keys:
                return Response(
                    {"error": f"'{key}' is not a rating dimension of this teamspace's KPI template."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= 100:
                return Response(
                    {"error": "A rating is a whole number between 0 and 100."}, status=status.HTTP_400_BAD_REQUEST
                )
            cleaned[(member_id, key)] = score

        now = timezone.now()
        # the first rating of a person in a cycle is the one that counts (several leads, several directors)
        labels = {dimension["key"]: dimension["label"] for dimension in dimensions}
        for (member_id, key), _ in cleaned.items():
            rating = (
                KPIMemberRating.objects.filter(team=team, ratee_id=member_id, dimension_key=key)
                .select_related("rater", "ratee")
                .order_by("-rated_at")
                .first()
            )
            if rating_in_cycle(rating, now):
                rater = rating.rater.display_name if rating.rater else "Someone"
                next_due = (rating.rated_at + timedelta(days=RATING_CADENCE_DAYS)).date().isoformat()
                return Response(
                    {
                        "error": f"{rater} already rated {rating.ratee.display_name} on "
                        f"{labels.get(key, key)} this cycle; the next rating opens on {next_due}."
                    },
                    status=status.HTTP_409_CONFLICT,
                )
        with transaction.atomic():
            KPIMemberRating.objects.bulk_create(
                [
                    KPIMemberRating(
                        workspace_id=team.workspace_id,
                        project_id=team.project_id,
                        team=team,
                        ratee_id=member_id,
                        rater=request.user,
                        dimension_key=key,
                        score=score,
                        rated_at=now,
                        created_by=request.user,
                    )
                    for (member_id, key), score in cleaned.items()
                ]
            )
        return Response(rating_panel(request.user, slug, team), status=status.HTTP_201_CREATED)
