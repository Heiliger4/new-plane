"""
Published boards are not public: only someone logged in who is a member or guest of the board's project (or an admin of
its workspace) opens one. Guests are invited; nobody gets in with the link alone.
"""

# Third party imports
from rest_framework.permissions import BasePermission

# Module imports
from plane.db.models import DeployBoard, ProjectMember


def can_open_project(user, project_id, workspace_id):
    from plane.utils.permissions.work_items import is_workspace_admin

    if not user or not user.is_authenticated or not project_id:
        return False
    if ProjectMember.objects.filter(project_id=project_id, member=user, is_active=True).exists():
        return True
    return is_workspace_admin(user, workspace_id=workspace_id)


class PublishedBoardAccess(BasePermission):
    message = "Log in with an account that was invited to this project."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        kwargs = view.kwargs
        boards = DeployBoard.objects.all()
        if kwargs.get("anchor"):
            board = boards.filter(anchor=kwargs["anchor"]).first()
        elif kwargs.get("project_id"):
            board = boards.filter(project_id=kwargs["project_id"], workspace__slug=kwargs.get("slug")).first()
        else:
            return True
        if board is None:
            # not published: the view answers 404
            return True
        return can_open_project(user, board.project_id, board.workspace_id)
