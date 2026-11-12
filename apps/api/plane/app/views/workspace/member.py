# Python imports
import uuid

# Django imports
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q, OuterRef, Subquery, IntegerField
from django.utils import timezone
from django.db.models.functions import Coalesce

# Third party modules
from rest_framework import status
from rest_framework.response import Response

from plane.utils.directors import apply_access_change, is_director
from plane.utils.global_teams import sync_member_teamspaces
from plane.utils.global_teams import place_in_global_team
from plane.app.permissions import WorkspaceEntityPermission, allow_permission, ROLE

# Module imports
from plane.app.serializers import (
    ProjectMemberRoleSerializer,
    WorkspaceMemberAdminSerializer,
    WorkspaceMemberMeSerializer,
    WorkSpaceMemberSerializer,
)
from plane.app.views.base import BaseAPIView
from plane.bgtasks.direct_user_welcome_email_task import direct_user_welcome_email
from plane.db.models import (
    DraftIssue,
    GlobalTeam,
    Profile,
    Project,
    GlobalTeamMember,
    ProjectMember,
    Session,
    TelegramConnection,
    User,
    UserAuditLog,
    Workspace,
    WorkspaceMember,
)
from plane.utils import telegram
from plane.utils.cache import invalidate_cache
from plane.utils.host import base_host
from plane.utils.url import contains_url
from plane.utils.permissions.access import ensure_roles
from plane.utils.permissions.registry import BUILT_IN_KEY_BY_BASE
from plane.utils.user_audit import get_password_policy_error, log_user_audit

from .. import BaseViewSet


class WorkSpaceMemberViewSet(BaseViewSet):
    serializer_class = WorkspaceMemberAdminSerializer
    model = WorkspaceMember

    search_fields = ["member__display_name", "member__first_name"]
    use_read_replica = True

    def get_queryset(self):
        return self.filter_queryset(
            super()
            .get_queryset()
            .filter(workspace__slug=self.kwargs.get("slug"))
            .select_related("member", "member__avatar_asset", "custom_role")
        )

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def list(self, request, slug):
        workspace_member = WorkspaceMember.objects.get(member=request.user, workspace__slug=slug, is_active=True)

        # Get all active workspace members
        workspace_members = self.get_queryset()
        if workspace_member.role > 5:
            serializer = WorkspaceMemberAdminSerializer(
                workspace_members, fields=("id", "member", "role", "is_director"), many=True
            )
        else:
            serializer = WorkSpaceMemberSerializer(
                workspace_members, fields=("id", "member", "role", "is_director"), many=True
            )
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def retrieve(self, request, slug, pk):
        workspace_member = WorkspaceMember.objects.get(member=request.user, workspace__slug=slug, is_active=True)

        try:
            # Get the specific workspace member by pk
            member = self.get_queryset().get(pk=pk)
        except WorkspaceMember.DoesNotExist:
            return Response(
                {"error": "Workspace member not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        if workspace_member.role > ROLE.GUEST.value:
            serializer = WorkspaceMemberAdminSerializer(member, fields=("id", "member", "role", "is_director"))
        else:
            serializer = WorkSpaceMemberSerializer(member, fields=("id", "member", "role", "is_director"))
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def partial_update(self, request, slug, pk):
        workspace_member = WorkspaceMember.objects.get(
            pk=pk, workspace__slug=slug, member__is_bot=False, is_active=True
        )
        if request.user.id == workspace_member.member_id:
            return Response(
                {"error": "You cannot update your own role"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = WorkSpaceMemberSerializer(workspace_member, data=request.data, partial=True)
        was_director = is_director(workspace_member.workspace_id, workspace_member.member_id)

        if serializer.is_valid():
            # If a user is moved to a guest role he can't have any other role in projects
            if serializer.validated_data.get("role") == ROLE.GUEST.value:
                ProjectMember.objects.filter(workspace__slug=slug, member_id=workspace_member.member_id).update(role=5)
            member = serializer.save()
            # A named role (e.g. Director) only applies on top of its own base role
            if member.custom_role_id and member.custom_role.base_role != member.role:
                member.custom_role = None
                member.save(update_fields=["custom_role", "updated_at"])
            apply_access_change(member.workspace_id, member.member_id, was_director)
            sync_member_teamspaces(member.workspace_id, [member.member_id], request.user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def destroy(self, request, slug, pk):
        # Check the user role who is deleting the user
        workspace_member = WorkspaceMember.objects.get(
            workspace__slug=slug, pk=pk, member__is_bot=False, is_active=True
        )

        # check requesting user role
        requesting_workspace_member = WorkspaceMember.objects.get(
            workspace__slug=slug, member=request.user, is_active=True
        )

        if str(workspace_member.id) == str(requesting_workspace_member.id):
            return Response(
                {"error": "You cannot remove yourself from the workspace. Please use leave workspace"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if requesting_workspace_member.role < workspace_member.role:
            return Response(
                {"error": "You cannot remove a user having role higher than you"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            Project.objects.annotate(
                total_members=Count("project_projectmember"),
                member_with_role=Count(
                    "project_projectmember",
                    filter=Q(
                        project_projectmember__member_id=workspace_member.member_id,
                        project_projectmember__role=20,
                    ),
                ),
            )
            .filter(total_members=1, member_with_role=1, workspace__slug=slug)
            .exists()
        ):
            return Response(
                {
                    "error": "User is a part of some projects where they are the only admin, they should either leave that project or promote another user to admin."  # noqa: E501
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Deactivate the users from the projects where the user is part of; the projects they worked in are
        # remembered so reactivating them gives them back (automatic access from their role comes back on its own)
        memberships = ProjectMember.objects.filter(
            workspace__slug=slug, member_id=workspace_member.member_id, is_active=True
        )
        project_ids = [
            str(pid) for pid in memberships.filter(director_access=False).values_list("project_id", flat=True)
        ]
        _ = memberships.update(is_active=False, updated_at=timezone.now())

        workspace_member.is_active = False
        workspace_member.save()
        sync_member_teamspaces(workspace_member.workspace_id, [workspace_member.member_id], request.user)
        log_user_audit(
            request=request,
            action=UserAuditLog.Action.MEMBER_SUSPENDED,
            target_user=workspace_member.member,
            workspace=workspace_member.workspace,
            metadata={"project_ids": project_ids},
        )

        # offboarding: someone removed from their last workspace no longer gets mentions in Telegram
        if not WorkspaceMember.objects.filter(member_id=workspace_member.member_id, is_active=True).exists():
            telegram.disconnect(
                workspace_member.member_id, TelegramConnection.Reason.OFFBOARDED, by=request.user, request=request
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @invalidate_cache(
        path="/api/workspaces/:slug/members/",
        url_params=True,
        user=False,
        multiple=True,
    )
    @invalidate_cache(path="/api/users/me/settings/")
    @invalidate_cache(path="api/users/me/workspaces/", user=False, multiple=True)
    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def leave(self, request, slug):
        workspace_member = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)

        # Check if the leaving user is the only admin of the workspace
        if (
            workspace_member.role == 20
            and not WorkspaceMember.objects.filter(workspace__slug=slug, role=20, is_active=True).count() > 1
        ):
            return Response(
                {
                    "error": "You cannot leave the workspace as you are the only admin of the workspace you will have to either delete the workspace or promote another user to admin."  # noqa: E501
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            Project.objects.annotate(
                total_members=Count("project_projectmember"),
                member_with_role=Count(
                    "project_projectmember",
                    filter=Q(
                        project_projectmember__member_id=request.user.id,
                        project_projectmember__role=20,
                    ),
                ),
            )
            .filter(total_members=1, member_with_role=1, workspace__slug=slug)
            .exists()
        ):
            return Response(
                {
                    "error": "You are a part of some projects where you are the only admin, you should either leave the project or promote another user to admin."  # noqa: E501
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # # Deactivate the users from the projects where the user is part of
        _ = ProjectMember.objects.filter(
            workspace__slug=slug, member_id=workspace_member.member_id, is_active=True
        ).update(is_active=False, updated_at=timezone.now())

        # # Deactivate the user
        workspace_member.is_active = False
        workspace_member.save()
        sync_member_teamspaces(workspace_member.workspace_id, [workspace_member.member_id], request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceMemberUserViewsEndpoint(BaseAPIView):
    def post(self, request, slug):
        workspace_member = WorkspaceMember.objects.get(workspace__slug=slug, member=request.user, is_active=True)
        workspace_member.view_props = request.data.get("view_props", {})
        workspace_member.save()

        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceMemberUserEndpoint(BaseAPIView):
    use_read_replica = True

    def get(self, request, slug):
        draft_issue_count = (
            DraftIssue.objects.filter(created_by=request.user, workspace_id=OuterRef("workspace_id"))
            .values("workspace_id")
            .annotate(count=Count("id"))
            .values("count")
        )

        workspace_member = (
            WorkspaceMember.objects.filter(member=request.user, workspace__slug=slug, is_active=True)
            .annotate(draft_issue_count=Coalesce(Subquery(draft_issue_count, output_field=IntegerField()), 0))
            .first()
        )
        serializer = WorkspaceMemberMeSerializer(workspace_member)
        return Response(serializer.data, status=status.HTTP_200_OK)


class WorkspaceProjectMemberEndpoint(BaseAPIView):
    serializer_class = ProjectMemberRoleSerializer
    model = ProjectMember

    permission_classes = [WorkspaceEntityPermission]

    def get(self, request, slug):
        # Fetch all project IDs where the user is involved
        project_ids = (
            ProjectMember.objects.filter(member=request.user, is_active=True)
            .values_list("project_id", flat=True)
            .distinct()
        )

        # Get all the project members in which the user is involved
        project_members = ProjectMember.objects.filter(
            workspace__slug=slug, project_id__in=project_ids, is_active=True
        ).select_related("project", "member", "workspace")
        project_members = ProjectMemberRoleSerializer(project_members, many=True).data

        project_members_dict = dict()

        # Construct a dictionary with project_id as key and project_members as value
        for project_member in project_members:
            project_id = project_member.pop("project")
            if str(project_id) not in project_members_dict:
                project_members_dict[str(project_id)] = []
            project_members_dict[str(project_id)].append(project_member)

        return Response(project_members_dict, status=status.HTTP_200_OK)


class WorkspaceMemberDirectCreateEndpoint(BaseAPIView):
    """Admin provisions an account with a temporary password and adds it to the workspace."""

    ALLOWED_ROLES = (ROLE.ADMIN.value, ROLE.MEMBER.value, ROLE.GUEST.value)

    @invalidate_cache(
        path="/api/workspaces/:slug/members/",
        url_params=True,
        user=False,
        multiple=True,
    )
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)

        email = (request.data.get("email") or "").strip().lower()
        first_name = (request.data.get("first_name") or "").strip()
        last_name = (request.data.get("last_name") or "").strip()
        password = request.data.get("password") or ""
        send_welcome_email = bool(request.data.get("send_welcome_email", False))
        # accounts are created for the workspace only; projects then pick from its members
        if request.data.get("project_id"):
            return Response(
                {"error": "Create the account in Settings, Members, then add the person to the project."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_email(email)
        except ValidationError:
            return Response({"error": "Enter a valid email address."}, status=status.HTTP_400_BAD_REQUEST)

        if not first_name or not last_name:
            return Response({"error": "First and last name are required."}, status=status.HTTP_400_BAD_REQUEST)

        # Any of the workspace's roles (C-Suite, Director, custom roles...) when role_id is given; otherwise a
        # built-in role
        custom_role = None
        if request.data.get("role_id"):
            named_role = next(
                (item for item in ensure_roles(workspace.id) if str(item.id) == str(request.data.get("role_id"))), None
            )
            if named_role is None:
                return Response({"error": "Choose one of the workspace's roles."}, status=status.HTTP_400_BAD_REQUEST)
            role = named_role.base_role
            # plain built-in roles are expressed by the base role alone, as when an admin assigns a role
            if named_role.key != BUILT_IN_KEY_BY_BASE.get(named_role.base_role):
                custom_role = named_role
        else:
            try:
                role = int(request.data.get("role", ROLE.MEMBER.value))
            except (TypeError, ValueError):
                role = None
        if role not in self.ALLOWED_ROLES:
            return Response({"error": "Invalid workspace role."}, status=status.HTTP_400_BAD_REQUEST)

        policy_error = get_password_policy_error(password)
        if policy_error:
            return Response({"error": policy_error}, status=status.HTTP_400_BAD_REQUEST)

        # The global teamspace they start in; without one they join the workspace's default team.
        global_team = None
        if request.data.get("global_team_id"):
            try:
                global_team = GlobalTeam.objects.filter(
                    pk=request.data.get("global_team_id"), workspace=workspace
                ).first()
            except (ValidationError, ValueError):
                global_team = None
            if global_team is None:
                return Response({"error": "Global teamspace not found."}, status=status.HTTP_400_BAD_REQUEST)

        if User.objects.filter(email=email).exists():
            return Response(
                {"error": "An account with this email already exists. Invite them instead."},
                status=status.HTTP_409_CONFLICT,
            )

        with transaction.atomic():
            user = User(
                email=email,
                username=uuid.uuid4().hex,
                first_name=first_name,
                last_name=last_name,
                display_name=User.get_display_name(email),
                is_password_autoset=False,
                is_password_change_required=True,
            )
            # Checked by get_password_policy_error above
            # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
            user.set_password(password)
            user.save()

            # The admin already supplied the profile and the workspace, so the
            # user lands straight in the workspace after changing the password.
            Profile.objects.create(
                user=user,
                is_onboarded=True,
                last_workspace_id=workspace.id,
                onboarding_step={
                    "profile_complete": True,
                    "workspace_create": True,
                    "workspace_invite": True,
                    "workspace_join": True,
                },
            )
            workspace_member = WorkspaceMember.objects.create(
                workspace=workspace, member=user, role=role, custom_role=custom_role
            )
            # their teamspace, and the projects their role lets them see (directors, admins...)
            place_in_global_team(workspace.id, [user.id], global_team.id if global_team else None)

        log_user_audit(
            request=request,
            action=UserAuditLog.Action.USER_DIRECT_CREATED,
            target_user=user,
            workspace=workspace,
            metadata={
                "role": role,
                "role_name": custom_role.name if custom_role else None,
                "send_welcome_email": send_welcome_email,
            },
        )

        if send_welcome_email:
            direct_user_welcome_email.delay(
                current_site=base_host(request=request, is_app=True),
                user_id=str(user.id),
                workspace_id=str(workspace.id),
                invitor_id=str(request.user.id),
            )

        serializer = WorkspaceMemberAdminSerializer(workspace_member, fields=("id", "member", "role", "is_director"))
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class WorkspaceMemberForcePasswordResetEndpoint(BaseAPIView):
    """Admin requires a member to change their password before doing anything else."""

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        workspace_member = (
            WorkspaceMember.objects.filter(pk=pk, workspace__slug=slug, member__is_bot=False, is_active=True)
            .select_related("member", "workspace")
            .first()
        )
        if workspace_member is None:
            return Response({"error": "Workspace member not found."}, status=status.HTTP_404_NOT_FOUND)

        if workspace_member.member_id == request.user.id:
            return Response(
                {"error": "You cannot force a password change on your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = workspace_member.member
        if not user.is_password_change_required:
            user.is_password_change_required = True
            user.save(update_fields=["is_password_change_required"])

        log_user_audit(
            request=request,
            action=UserAuditLog.Action.PASSWORD_CHANGE_FORCED,
            target_user=user,
            workspace=workspace_member.workspace,
        )
        return Response({"is_password_change_required": True}, status=status.HTTP_200_OK)


def _managed_member(request, slug, pk, active_only=True):
    """
    The workspace member an admin is acting on, or an error Response: not a bot, not the admin themselves, not the
    workspace owner, and not someone with a higher role.
    """
    members = WorkspaceMember.objects.filter(pk=pk, workspace__slug=slug, member__is_bot=False)
    if active_only:
        members = members.filter(is_active=True)
    workspace_member = members.select_related("member", "workspace").first()
    if workspace_member is None:
        return None, Response({"error": "Workspace member not found."}, status=status.HTTP_404_NOT_FOUND)
    if workspace_member.member_id == request.user.id:
        return None, Response(
            {"error": "Change your own account in your profile settings."}, status=status.HTTP_400_BAD_REQUEST
        )
    if workspace_member.member_id == workspace_member.workspace.owner_id:
        return None, Response(
            {"error": "The workspace owner's account can't be changed here."}, status=status.HTTP_400_BAD_REQUEST
        )
    requester = WorkspaceMember.objects.filter(workspace__slug=slug, member=request.user, is_active=True).first()
    if requester is None or requester.role < workspace_member.role:
        return None, Response(
            {"error": "You cannot manage someone with a higher role than yours."}, status=status.HTTP_400_BAD_REQUEST
        )
    return workspace_member, None


def _sole_admin_projects(workspace_member):
    """Names of projects where this person is the only member and its admin (they can't be left without one)."""
    return list(
        Project.objects.annotate(
            total_members=Count("project_projectmember", filter=Q(project_projectmember__is_active=True)),
            member_with_role=Count(
                "project_projectmember",
                filter=Q(
                    project_projectmember__member_id=workspace_member.member_id,
                    project_projectmember__role=20,
                    project_projectmember__is_active=True,
                ),
            ),
        )
        .filter(total_members=1, member_with_role=1, workspace_id=workspace_member.workspace_id)
        .values_list("name", flat=True)
    )


class WorkspaceMemberDetailsEndpoint(BaseAPIView):
    """An admin corrects a member's name: first name, last name and display name (active or suspended)."""

    FIELDS = ("first_name", "last_name", "display_name")

    @invalidate_cache(path="/api/workspaces/:slug/members/", url_params=True, user=False, multiple=True)
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, pk):
        workspace_member, error = _managed_member(request, slug, pk, active_only=False)
        if error:
            return error
        user = workspace_member.member
        changes = {}
        for field in self.FIELDS:
            if field not in request.data:
                continue
            value = request.data.get(field)
            if not isinstance(value, str):
                return Response({"error": f"{field} must be text."}, status=status.HTTP_400_BAD_REQUEST)
            value = value.strip()
            label = field.replace("_", " ").capitalize()
            if field != "last_name" and not value:
                return Response({"error": f"{label} is required."}, status=status.HTTP_400_BAD_REQUEST)
            if len(value) > 255:
                return Response(
                    {"error": f"{label} must be at most 255 characters."}, status=status.HTTP_400_BAD_REQUEST
                )
            if contains_url(value):
                return Response({"error": f"{label} cannot contain a URL."}, status=status.HTTP_400_BAD_REQUEST)
            if field == "display_name" and " " in value:
                return Response({"error": "Display name cannot contain spaces."}, status=status.HTTP_400_BAD_REQUEST)
            if value != getattr(user, field):
                changes[field] = {"from": getattr(user, field), "to": value}
                setattr(user, field, value)
        if changes:
            user.save(update_fields=list(changes))
            log_user_audit(
                request=request,
                action=UserAuditLog.Action.MEMBER_DETAILS_UPDATED,
                target_user=user,
                workspace=workspace_member.workspace,
                metadata={"changes": changes},
            )
        serializer = WorkspaceMemberAdminSerializer(workspace_member, fields=("id", "member", "role", "is_director"))
        return Response(serializer.data, status=status.HTTP_200_OK)


class WorkspaceMemberReactivateEndpoint(BaseAPIView):
    """
    An admin makes a suspended (removed) member active again: back in the workspace with their role, back in the
    projects they worked in when they were suspended, and with the access their role gives.
    """

    @invalidate_cache(path="/api/workspaces/:slug/members/", url_params=True, user=False, multiple=True)
    @invalidate_cache(path="api/users/me/workspaces/", user=False, multiple=True)
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        workspace_member, error = _managed_member(request, slug, pk, active_only=False)
        if error:
            return error
        if workspace_member.is_active:
            return Response({"error": "This member is already active."}, status=status.HTTP_400_BAD_REQUEST)
        user = workspace_member.member
        if not user.is_active:
            return Response(
                {"error": "This account is turned off, so it can't be made active in the workspace."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        workspace = workspace_member.workspace
        suspension = (
            UserAuditLog.objects.filter(
                target_user=user, workspace=workspace, action=UserAuditLog.Action.MEMBER_SUSPENDED
            )
            .order_by("-created_at")
            .first()
        )
        project_ids = (suspension.metadata or {}).get("project_ids", []) if suspension else []
        with transaction.atomic():
            workspace_member.is_active = True
            workspace_member.save(update_fields=["is_active", "updated_at"])
            restored = ProjectMember.objects.filter(
                workspace=workspace,
                member=user,
                project_id__in=project_ids,
                project__deleted_at__isnull=True,
                is_active=False,
            ).update(is_active=True, director_access=False, updated_at=timezone.now())
            # their teamspace, and the projects their role lets them see
            place_in_global_team(workspace.id, [user.id])
        sync_member_teamspaces(workspace.id, [user.id], request.user)
        log_user_audit(
            request=request,
            action=UserAuditLog.Action.MEMBER_REACTIVATED,
            target_user=user,
            workspace=workspace,
            metadata={"restored_project_count": restored},
        )
        serializer = WorkspaceMemberAdminSerializer(workspace_member, fields=("id", "member", "role", "is_director"))
        return Response({**serializer.data, "restored_project_count": restored}, status=status.HTTP_200_OK)


class WorkspaceMemberDeleteEndpoint(BaseAPIView):
    """
    An admin deletes a member for good (active or suspended): they leave the workspace's member list, its projects
    and teamspaces, and, when they belong to no other workspace, their account is turned off and signed out
    everywhere. What they did (work items, comments, history) stays, under their name.
    """

    @invalidate_cache(path="/api/workspaces/:slug/members/", url_params=True, user=False, multiple=True)
    @invalidate_cache(path="api/users/me/workspaces/", user=False, multiple=True)
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        workspace_member, error = _managed_member(request, slug, pk, active_only=False)
        if error:
            return error
        blocking = _sole_admin_projects(workspace_member)
        if blocking:
            return Response(
                {
                    "error": "They are the only member and admin of "
                    + ", ".join(blocking)
                    + ". Add another admin to those projects first."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = workspace_member.member
        workspace = workspace_member.workspace
        with transaction.atomic():
            ProjectMember.objects.filter(workspace=workspace, member=user).update(
                is_active=False, director_access=False, updated_at=timezone.now()
            )
            GlobalTeamMember.objects.filter(workspace=workspace, member=user).delete(soft=False)
            GlobalTeam.objects.filter(workspace=workspace, director=user).update(director=None)
            # kept as deleted rather than erased: names in the history and activity log still resolve
            WorkspaceMember.objects.filter(pk=workspace_member.pk).update(
                is_active=False, deleted_at=timezone.now(), updated_at=timezone.now()
            )
            account_disabled = not WorkspaceMember.objects.filter(member=user, is_active=True).exists()
            if account_disabled:
                user.is_active = False
                # sign-in refuses a turned-off account only when it was logged out (otherwise it turns a
                # provisioned account on at first sign-in), as Plane's own account deactivation does
                user.last_logout_time = timezone.now()
                user.save(update_fields=["is_active", "last_logout_time"])
                # signed out everywhere
                Session.objects.filter(user_id=str(user.id)).delete()
        sync_member_teamspaces(workspace.id, [user.id], request.user)
        if account_disabled:
            telegram.disconnect(user.id, TelegramConnection.Reason.OFFBOARDED, by=request.user, request=request)
        log_user_audit(
            request=request,
            action=UserAuditLog.Action.MEMBER_DELETED,
            target_user=user,
            workspace=workspace,
            metadata={"account_disabled": account_disabled},
        )
        return Response({"account_disabled": account_disabled}, status=status.HTTP_200_OK)


class WorkspaceMemberPasswordResetEndpoint(BaseAPIView):
    """
    An admin sets a new password for a member (e.g. one who is locked out). They are signed out everywhere and, unless
    the admin turns it off, must choose their own password when they next sign in.
    """

    @invalidate_cache(path="/api/workspaces/:slug/members/", url_params=True, user=False, multiple=True)
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        workspace_member, error = _managed_member(request, slug, pk)
        if error:
            return error
        password = request.data.get("password")
        if not isinstance(password, str):
            return Response({"error": "Enter a new password."}, status=status.HTTP_400_BAD_REQUEST)
        policy_error = get_password_policy_error(password)
        if policy_error:
            return Response({"error": policy_error}, status=status.HTTP_400_BAD_REQUEST)
        require_change = request.data.get("require_change", True)
        if not isinstance(require_change, bool):
            return Response({"error": "require_change must be true or false."}, status=status.HTTP_400_BAD_REQUEST)
        user = workspace_member.member
        # Checked by get_password_policy_error above
        # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
        user.set_password(password)
        user.is_password_autoset = False
        user.is_password_change_required = require_change
        user.save(update_fields=["password", "is_password_autoset", "is_password_change_required"])
        # the old password (and anyone signed in with it) no longer works
        Session.objects.filter(user_id=str(user.id)).delete()
        log_user_audit(
            request=request,
            action=UserAuditLog.Action.PASSWORD_RESET_BY_ADMIN,
            target_user=user,
            workspace=workspace_member.workspace,
            metadata={"require_change": require_change},
        )
        return Response({"is_password_change_required": require_change}, status=status.HTTP_200_OK)
