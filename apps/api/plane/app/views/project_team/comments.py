# Django imports
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.project_team import ProjectTeamCommentSerializer, ProjectTeamViewSerializer
from plane.bgtasks.mention_notification_task import teamspace_comment_mention_notifications
from plane.db.models import ProjectTeamComment, ProjectTeamView

from .. import BaseAPIView
from .helpers import get_project_team, is_project_admin, is_team_member, record_team_activity


class ProjectTeamCommentEndpoint(BaseAPIView):
    """Teamspace discussion. Any non-guest project member can read and comment; authors edit their own."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        comments = ProjectTeamComment.objects.filter(team=team).order_by("created_at")
        return Response(ProjectTeamCommentSerializer(comments, many=True).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        serializer = ProjectTeamCommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(team=team, project_id=team.project_id, actor=request.user)
        record_team_activity(team, request.user, "created", field="comment", new_identifier=comment.id)
        # people tagged with @ are notified
        teamspace_comment_mention_notifications.delay(comment_id=str(comment.id), actor_id=str(request.user.id))
        return Response(ProjectTeamCommentSerializer(comment).data, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, team_id, comment_id):
        team = get_project_team(slug, project_id, team_id)
        comment = get_object_or_404(ProjectTeamComment, pk=comment_id, team=team)
        if comment.actor_id != request.user.id:
            return Response({"error": "Only the author can edit this comment."}, status=status.HTTP_403_FORBIDDEN)
        old_html = comment.comment_html
        serializer = ProjectTeamCommentSerializer(
            comment, data={"comment_html": request.data.get("comment_html")}, partial=True
        )
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(edited_at=timezone.now())
        # only people newly tagged by the edit are notified
        teamspace_comment_mention_notifications.delay(
            comment_id=str(comment.id), actor_id=str(request.user.id), old_html=old_html
        )
        return Response(ProjectTeamCommentSerializer(comment).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, team_id, comment_id):
        team = get_project_team(slug, project_id, team_id)
        comment = get_object_or_404(ProjectTeamComment, pk=comment_id, team=team)
        if comment.actor_id != request.user.id and not is_project_admin(request.user, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        comment.delete()
        record_team_activity(team, request.user, "deleted", field="comment", old_identifier=comment.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectTeamViewEndpoint(BaseAPIView):
    """
    Saved filters over the teamspace work items. Every project member with teamspace access can read them;
    teamspace members and admins can create; owners and admins can change or delete.
    """

    def can_create(self, request, slug, project_id, team):
        return is_team_member(request.user, team) or is_project_admin(request.user, slug, project_id)

    def can_manage(self, request, slug, project_id, view):
        return view.owned_by_id == request.user.id or is_project_admin(request.user, slug, project_id)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id, view_id=None):
        team = get_project_team(slug, project_id, team_id)
        if view_id:
            view = get_object_or_404(ProjectTeamView, pk=view_id, team=team)
            return Response(ProjectTeamViewSerializer(view).data, status=status.HTTP_200_OK)
        views = ProjectTeamView.objects.filter(team=team).order_by("-created_at")
        return Response(ProjectTeamViewSerializer(views, many=True).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        if not self.can_create(request, slug, project_id, team):
            return Response(
                {"error": "Only teamspace members can create teamspace views."}, status=status.HTTP_403_FORBIDDEN
            )
        serializer = ProjectTeamViewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        view = serializer.save(team=team, project_id=team.project_id, owned_by=request.user)
        record_team_activity(team, request.user, "created", field="view", new_value=view.name, new_identifier=view.id)
        return Response(ProjectTeamViewSerializer(view).data, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, team_id, view_id):
        team = get_project_team(slug, project_id, team_id)
        view = get_object_or_404(ProjectTeamView, pk=view_id, team=team)
        if not self.can_manage(request, slug, project_id, view):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ProjectTeamViewSerializer(view, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        view = serializer.save()
        return Response(ProjectTeamViewSerializer(view).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, team_id, view_id):
        team = get_project_team(slug, project_id, team_id)
        view = get_object_or_404(ProjectTeamView, pk=view_id, team=team)
        if not self.can_manage(request, slug, project_id, view):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        view.delete()
        record_team_activity(team, request.user, "deleted", field="view", old_value=view.name, old_identifier=view.id)
        return Response(status=status.HTTP_204_NO_CONTENT)
