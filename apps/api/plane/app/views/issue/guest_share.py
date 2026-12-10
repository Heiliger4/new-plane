"""
Sharing a work item with the project's guests. Guests see the work items they created and those shared with them;
sharing also subscribes the guest, so they hear about its comments and changes.
"""

# Django imports
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, IssueSubscriber, ProjectMember, WorkItemGuestShare

from ..base import BaseAPIView


def _domain(email):
    return email.split("@", 1)[1] if email and "@" in email else ""


def _person(user):
    return {
        "id": str(user.id),
        "display_name": user.display_name,
        "avatar_url": user.avatar_url,
        "organization": _domain(user.email),
    }


def _data(issue):
    shares = WorkItemGuestShare.objects.filter(issue=issue).select_related("guest").order_by("created_at")
    guests = (
        ProjectMember.objects.filter(project_id=issue.project_id, role=ROLE.GUEST.value, is_active=True)
        .select_related("member")
        .order_by("member__display_name")
    )
    return {
        "shared": [_person(share.guest) for share in shares],
        "guests": [_person(member.member) for member in guests],
    }


class WorkItemGuestShareEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        issue = get_object_or_404(Issue.issue_objects, pk=issue_id, project_id=project_id, workspace__slug=slug)
        return Response(_data(issue))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        issue = get_object_or_404(Issue.issue_objects, pk=issue_id, project_id=project_id, workspace__slug=slug)
        guest_id = request.data.get("guest_id")
        member = ProjectMember.objects.filter(
            project_id=project_id, member_id=guest_id, role=ROLE.GUEST.value, is_active=True
        ).first()
        if not member:
            return Response({"error": "Pick a guest of this project."}, status=status.HTTP_400_BAD_REQUEST)
        WorkItemGuestShare.objects.get_or_create(issue=issue, guest_id=member.member_id, project_id=project_id)
        IssueSubscriber.objects.get_or_create(issue=issue, subscriber_id=member.member_id, project_id=project_id)
        return Response(_data(issue), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, issue_id, guest_id):
        issue = get_object_or_404(Issue.issue_objects, pk=issue_id, project_id=project_id, workspace__slug=slug)
        WorkItemGuestShare.objects.filter(issue=issue, guest_id=guest_id).delete()
        IssueSubscriber.objects.filter(issue=issue, subscriber_id=guest_id).delete()
        return Response(_data(issue))
