# Django imports
from django.db.models import Avg, Count, Q, Sum
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

# Module imports
from plane.app.serializers.performance import CodeReviewLogSerializer
from plane.db.models import CodeReviewLog, Issue, ProjectMember
from plane.utils.performance.access import is_workspace_admin, lead_project_ids
from plane.utils.performance.points import allocate_code_review_points

from .. import BaseAPIView
from .helpers import get_project_for_member, require_project_lead_or_admin, require_workspace_member


def summarize(queryset):
    totals = queryset.aggregate(
        total=Count("id"),
        approved=Count("id", filter=Q(approval_status=CodeReviewLog.ApprovalStatus.APPROVED)),
        changes_requested=Count("id", filter=Q(approval_status=CodeReviewLog.ApprovalStatus.CHANGES_REQUESTED)),
        comments=Sum("comments_count"),
        average_duration=Avg("review_duration_seconds"),
        average_quality=Avg("quality_score"),
    )
    total = totals["total"] or 0
    by_reviewer = list(
        queryset.values("reviewer_id")
        .annotate(
            total=Count("id"),
            approved=Count("id", filter=Q(approval_status=CodeReviewLog.ApprovalStatus.APPROVED)),
            comments=Sum("comments_count"),
            average_duration=Avg("review_duration_seconds"),
        )
        .order_by("-total")
    )
    return {
        "total": total,
        "approved": totals["approved"] or 0,
        "changes_requested": totals["changes_requested"] or 0,
        "approval_rate": round((totals["approved"] or 0) * 100 / total, 1) if total else 0,
        "comments": totals["comments"] or 0,
        "average_turnaround_seconds": int(totals["average_duration"] or 0),
        "average_quality_score": round(totals["average_quality"], 1) if totals["average_quality"] is not None else None,
        "by_reviewer": [
            {
                "reviewer_id": str(row["reviewer_id"]),
                "total": row["total"],
                "approved": row["approved"],
                "comments": row["comments"] or 0,
                "average_turnaround_seconds": int(row["average_duration"] or 0),
            }
            for row in by_reviewer
        ],
    }


class CodeReviewLogEndpoint(BaseAPIView):
    """Code review log for leads and directors: project leads, team leads and admins only."""

    def check_access(self, request, slug, project_id):
        get_project_for_member(request.user, slug, project_id)
        require_project_lead_or_admin(request.user, slug, project_id)

    def validate_people(self, project_id, data):
        for field in ("reviewer", "lead_or_director"):
            user_id = data.get(field)
            if (
                user_id
                and not ProjectMember.objects.filter(
                    project_id=project_id, member_id=getattr(user_id, "id", user_id), is_active=True
                ).exists()
            ):
                raise ValidationError({field: "Must be a member of this project."})
        issue = data.get("issue")
        if issue is not None and str(issue.project_id) != str(project_id):
            raise ValidationError({"issue": "The work item must belong to this project."})

    def get(self, request, slug, project_id):
        self.check_access(request, slug, project_id)
        queryset = CodeReviewLog.objects.filter(project_id=project_id, workspace__slug=slug).select_related("issue")
        if request.GET.get("reviewer_id"):
            queryset = queryset.filter(reviewer_id=request.GET.get("reviewer_id"))
        if request.GET.get("issue_id"):
            queryset = queryset.filter(issue_id=request.GET.get("issue_id"))
        return Response(
            {
                "summary": summarize(queryset),
                "results": CodeReviewLogSerializer(queryset.order_by("-reviewed_at")[:200], many=True).data,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, slug, project_id):
        self.check_access(request, slug, project_id)
        serializer = CodeReviewLogSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.validate_people(project_id, serializer.validated_data)
        get_object_or_404(Issue.issue_objects, pk=serializer.validated_data["issue"].id, project_id=project_id)
        review = serializer.save(
            project_id=project_id,
            lead_or_director=serializer.validated_data.get("lead_or_director") or request.user,
        )
        allocate_code_review_points(review)
        return Response(CodeReviewLogSerializer(review).data, status=status.HTTP_201_CREATED)

    def patch(self, request, slug, project_id, pk):
        self.check_access(request, slug, project_id)
        review = get_object_or_404(CodeReviewLog, pk=pk, project_id=project_id, workspace__slug=slug)
        serializer = CodeReviewLogSerializer(review, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.validate_people(project_id, serializer.validated_data)
        review = serializer.save()
        allocate_code_review_points(review)
        return Response(CodeReviewLogSerializer(review).data, status=status.HTTP_200_OK)

    def delete(self, request, slug, project_id, pk):
        self.check_access(request, slug, project_id)
        get_object_or_404(CodeReviewLog, pk=pk, project_id=project_id, workspace__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CodeReviewAccessEndpoint(BaseAPIView):
    """
    Where the signed-in person may use the code review log, so the app shows it only there: everywhere for workspace
    admins, otherwise the projects they lead or administer. The log itself checks again on every request.
    """

    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        if is_workspace_admin(request.user, slug):
            return Response({"all_projects": True, "project_ids": []}, status=status.HTTP_200_OK)
        return Response(
            {"all_projects": False, "project_ids": lead_project_ids(request.user, slug)}, status=status.HTTP_200_OK
        )
