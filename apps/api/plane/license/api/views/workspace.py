# Third party imports
from rest_framework.response import Response
from rest_framework import status
from django.db import IntegrityError
from django.db.models import OuterRef, Func, F

# Module imports
from plane.utils.global_teams import place_in_global_team
from plane.app.views.base import BaseAPIView
from plane.license.api.permissions import InstanceAdminPermission
from plane.db.models import Workspace, WorkspaceMember, Project
from plane.license.api.serializers import WorkspaceSerializer
from plane.utils.constants import RESTRICTED_WORKSPACE_SLUGS


class InstanceWorkSpaceAvailabilityCheckEndpoint(BaseAPIView):
    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        slug = request.GET.get("slug", False)

        if not slug or slug == "":
            return Response(
                {"error": "Workspace Slug is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        workspace = Workspace.objects.filter(slug__iexact=slug).exists() or slug in RESTRICTED_WORKSPACE_SLUGS
        return Response({"status": not workspace}, status=status.HTTP_200_OK)


class InstanceWorkSpaceEndpoint(BaseAPIView):
    model = Workspace
    serializer_class = WorkspaceSerializer
    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        project_count = (
            Project.objects.filter(workspace_id=OuterRef("id"))
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        )

        member_count = (
            WorkspaceMember.objects.filter(workspace=OuterRef("id"), member__is_bot=False, is_active=True)
            .select_related("owner")
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        )

        workspaces = Workspace.objects.annotate(total_projects=project_count, total_members=member_count)

        # Add search functionality
        search = request.query_params.get("search", None)
        if search:
            workspaces = workspaces.filter(name__icontains=search)

        return self.paginate(
            request=request,
            queryset=workspaces,
            on_results=lambda results: WorkspaceSerializer(results, many=True).data,
            max_per_page=10,
            default_per_page=10,
        )

    def post(self, request):
        try:
            serializer = WorkspaceSerializer(data=request.data)

            slug = request.data.get("slug", False)
            name = request.data.get("name", False)

            if not name or not slug:
                return Response(
                    {"error": "Both name and slug are required"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if len(name) > 80 or len(slug) > 48:
                return Response(
                    {"error": "The maximum length for name is 80 and for slug is 48"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if serializer.is_valid(raise_exception=True):
                serializer.save(owner=request.user)
                # Create Workspace member
                _ = WorkspaceMember.objects.create(
                    workspace_id=serializer.data["id"],
                    member=request.user,
                    role=20,
                    company_role=request.data.get("company_role", ""),
                )
                place_in_global_team(serializer.data["id"], [request.user.id])
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response(
                [serializer.errors[error][0] for error in serializer.errors],
                status=status.HTTP_400_BAD_REQUEST,
            )

        except IntegrityError as e:
            if "already exists" in str(e):
                return Response(
                    {"slug": "The workspace with the slug already exists"},
                    status=status.HTTP_409_CONFLICT,
                )


class InstanceWorkspaceEnterEndpoint(BaseAPIView):
    """
    The Super Admin (an instance admin) enters any workspace with full privileges: they become (or stay) a
    workspace Admin there. Recorded in that workspace's activity log, so its admins can see who came in and when.
    """

    permission_classes = [InstanceAdminPermission]

    def post(self, request, workspace_id):
        from django.shortcuts import get_object_or_404

        from plane.db.models import WorkspaceActivityLog
        from plane.utils.ip_address import get_client_ip

        workspace = get_object_or_404(Workspace, pk=workspace_id)
        member = WorkspaceMember.all_objects.filter(workspace=workspace, member=request.user).first()
        if member is None:
            WorkspaceMember.objects.create(workspace=workspace, member=request.user, role=20)
            place_in_global_team(workspace.id, [request.user.id])
        elif member.role != 20 or not member.is_active or member.deleted_at is not None:
            member.role, member.is_active, member.deleted_at = 20, True, None
            member.save(update_fields=["role", "is_active", "deleted_at", "updated_at"])
        WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=request.user,
            action="action",
            resource_type="account",
            resource_id=str(request.user.id),
            resource_name=request.user.display_name or request.user.email,
            verb="super-admin-entered",
            changes=[{"field": "role", "value": "Admin (Super Admin)"}],
            method=request.method,
            path=request.path[:500],
            status_code=200,
            ip_address=(get_client_ip(request) or "")[:64],
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        )
        return Response({"slug": workspace.slug}, status=status.HTTP_200_OK)
