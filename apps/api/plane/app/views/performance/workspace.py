# Python imports
import uuid

# Django imports
from django.conf import settings
from django.db.models import Q
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

# Module imports
from plane.app.serializers.performance import (
    AwardImageSerializer,
    DeveloperPointLedgerSerializer,
    DeveloperPointRuleSerializer,
    KPIDefinitionSerializer,
    KPIEvaluationSerializer,
    KPIPerformanceLevelSerializer,
    KPIRewardSerializer,
    UnderperformanceFlagSerializer,
    WorkspacePerformanceSettingSerializer,
)
from plane.db.models import (
    AwardImage,
    DeveloperPointLedger,
    DeveloperPointRule,
    FileAsset,
    KPIDefinition,
    KPIEvaluation,
    KPIPerformanceLevel,
    KPIReward,
    UnderperformanceFlag,
)
from plane.settings.storage import S3Storage
from plane.utils.path_validator import sanitize_filename
from plane.utils.performance.access import is_any_lead_or_admin, is_workspace_admin
from plane.utils.performance.leaderboard import build_leaderboard, employee_of_the_month
from plane.utils.performance.scoring import month_bounds

from plane.utils.kpi_framework.access import can_view_all_scores
from plane.utils.permissions.access import has_permission
from plane.utils.permissions.registry import PERFORMANCE_MANAGE_SPOTLIGHT

from .. import BaseAPIView
from .helpers import (
    get_or_create_settings,
    get_workspace,
    parse_month,
    require_any_lead_or_admin,
    require_spotlight_manager,
    require_workspace_admin,
    require_workspace_member,
)

AWARD_IMAGE_ENTITY_TYPE = "AWARD_IMAGE"
ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp", "image/jpg", "image/gif"]


class PerformanceSettingEndpoint(BaseAPIView):
    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        setting = get_or_create_settings(get_workspace(slug))
        data = WorkspacePerformanceSettingSerializer(setting).data
        # Whether this user may change the spotlight settings and award pictures
        data["is_admin"] = has_permission(request.user, PERFORMANCE_MANAGE_SPOTLIGHT, workspace_slug=slug)
        data["is_lead_or_admin"] = is_any_lead_or_admin(request.user, slug)
        return Response(data, status=status.HTTP_200_OK)

    def patch(self, request, slug):
        require_spotlight_manager(request.user, slug)
        setting = get_or_create_settings(get_workspace(slug))
        serializer = WorkspacePerformanceSettingSerializer(setting, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class KPIDefinitionEndpoint(BaseAPIView):
    """Open-ended KPIs. Everyone in the workspace can read them; only admins/owners can change them."""

    def queryset(self, slug):
        return KPIDefinition.objects.filter(workspace__slug=slug).prefetch_related("levels", "levels__rewards")

    def get(self, request, slug, pk=None):
        require_workspace_member(request.user, slug)
        if pk:
            return Response(KPIDefinitionSerializer(get_object_or_404(self.queryset(slug), pk=pk)).data)
        return Response(KPIDefinitionSerializer(self.queryset(slug), many=True).data, status=status.HTTP_200_OK)

    def post(self, request, slug):
        require_workspace_admin(request.user, slug)
        workspace = get_workspace(slug)
        serializer = KPIDefinitionSerializer(data=request.data, context={"workspace_id": workspace.id})
        serializer.is_valid(raise_exception=True)
        kpi = serializer.save(workspace=workspace)
        return Response(KPIDefinitionSerializer(kpi).data, status=status.HTTP_201_CREATED)

    def patch(self, request, slug, pk):
        require_workspace_admin(request.user, slug)
        kpi = get_object_or_404(self.queryset(slug), pk=pk)
        serializer = KPIDefinitionSerializer(
            kpi, data=request.data, partial=True, context={"workspace_id": kpi.workspace_id}
        )
        serializer.is_valid(raise_exception=True)
        kpi = serializer.save()
        return Response(KPIDefinitionSerializer(self.queryset(slug).get(pk=kpi.pk)).data, status=status.HTTP_200_OK)

    def delete(self, request, slug, pk):
        require_workspace_admin(request.user, slug)
        # Past evaluations keep their frozen snapshot; only the live configuration goes away
        get_object_or_404(KPIDefinition, pk=pk, workspace__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class KPIPerformanceLevelEndpoint(BaseAPIView):
    def post(self, request, slug, kpi_id):
        require_workspace_admin(request.user, slug)
        kpi = get_object_or_404(KPIDefinition, pk=kpi_id, workspace__slug=slug)
        serializer = KPIPerformanceLevelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        level = serializer.save(kpi=kpi, workspace_id=kpi.workspace_id)
        return Response(KPIPerformanceLevelSerializer(level).data, status=status.HTTP_201_CREATED)

    def patch(self, request, slug, kpi_id, pk):
        require_workspace_admin(request.user, slug)
        level = get_object_or_404(KPIPerformanceLevel, pk=pk, kpi_id=kpi_id, workspace__slug=slug)
        serializer = KPIPerformanceLevelSerializer(level, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, slug, kpi_id, pk):
        require_workspace_admin(request.user, slug)
        get_object_or_404(KPIPerformanceLevel, pk=pk, kpi_id=kpi_id, workspace__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class KPIRewardEndpoint(BaseAPIView):
    def post(self, request, slug, level_id):
        require_workspace_admin(request.user, slug)
        level = get_object_or_404(KPIPerformanceLevel, pk=level_id, workspace__slug=slug)
        serializer = KPIRewardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reward = serializer.save(performance_level=level, workspace_id=level.workspace_id)
        return Response(KPIRewardSerializer(reward).data, status=status.HTTP_201_CREATED)

    def patch(self, request, slug, level_id, pk):
        require_workspace_admin(request.user, slug)
        reward = get_object_or_404(KPIReward, pk=pk, performance_level_id=level_id, workspace__slug=slug)
        serializer = KPIRewardSerializer(reward, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, slug, level_id, pk):
        require_workspace_admin(request.user, slug)
        get_object_or_404(KPIReward, pk=pk, performance_level_id=level_id, workspace__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class KPIEvaluationEndpoint(BaseAPIView):
    """Historical, frozen KPI snapshots. Read-only for everyone in the workspace."""

    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        queryset = KPIEvaluation.objects.filter(workspace__slug=slug)
        # scores are shared with the workspace's members and admins; a guest sees only their own
        if not can_view_all_scores(request.user, slug):
            queryset = queryset.filter(developer=request.user)
        developer_id = request.GET.get("developer_id")
        if developer_id:
            queryset = queryset.filter(developer_id=developer_id)
        if request.GET.get("month"):
            queryset = queryset.filter(period_start=parse_month(request.GET.get("month")))
        if request.GET.get("kpi_id"):
            queryset = queryset.filter(kpi_id=request.GET.get("kpi_id"))
        queryset = queryset.order_by("-evaluated_at")[:200]
        return Response(KPIEvaluationSerializer(queryset, many=True).data, status=status.HTTP_200_OK)


class DeveloperPointRuleEndpoint(BaseAPIView):
    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        rules = DeveloperPointRule.objects.filter(workspace__slug=slug)
        return Response(DeveloperPointRuleSerializer(rules, many=True).data, status=status.HTTP_200_OK)

    def post(self, request, slug):
        require_workspace_admin(request.user, slug)
        workspace = get_workspace(slug)
        serializer = DeveloperPointRuleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rule = serializer.save(workspace=workspace)
        return Response(DeveloperPointRuleSerializer(rule).data, status=status.HTTP_201_CREATED)

    def patch(self, request, slug, pk):
        require_workspace_admin(request.user, slug)
        rule = get_object_or_404(DeveloperPointRule, pk=pk, workspace__slug=slug)
        serializer = DeveloperPointRuleSerializer(rule, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, slug, pk):
        require_workspace_admin(request.user, slug)
        get_object_or_404(DeveloperPointRule, pk=pk, workspace__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PointLedgerEndpoint(BaseAPIView):
    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        queryset = DeveloperPointLedger.objects.filter(workspace__slug=slug).select_related("rule")
        if not can_view_all_scores(request.user, slug):
            queryset = queryset.filter(developer=request.user)
        developer_id = request.GET.get("developer_id")
        if developer_id:
            queryset = queryset.filter(developer_id=developer_id)
        if request.GET.get("month"):
            start, end = month_bounds(parse_month(request.GET.get("month")))
            queryset = queryset.filter(created_at__date__gte=start, created_at__date__lte=end)
        queryset = queryset.order_by("-created_at")[:200]
        return Response(DeveloperPointLedgerSerializer(queryset, many=True).data, status=status.HTTP_200_OK)


class UnderperformanceFlagEndpoint(BaseAPIView):
    """Early intervention flags: admins see all, leads see the ones addressed to them."""

    def queryset(self, request, slug):
        queryset = UnderperformanceFlag.objects.filter(workspace__slug=slug).select_related("evaluation")
        if is_workspace_admin(request.user, slug):
            return queryset
        return queryset.filter(Q(team_lead=request.user) | Q(director=request.user))

    def get(self, request, slug):
        require_any_lead_or_admin(request.user, slug)
        queryset = self.queryset(request, slug)
        if request.GET.get("status"):
            queryset = queryset.filter(status=request.GET.get("status"))
        return Response(UnderperformanceFlagSerializer(queryset[:200], many=True).data, status=status.HTTP_200_OK)

    def patch(self, request, slug, pk):
        require_any_lead_or_admin(request.user, slug)
        flag = get_object_or_404(self.queryset(request, slug), pk=pk)
        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        if not is_workspace_admin(request.user, slug):
            # Only admins reassign who reviews the flag
            data.pop("team_lead", None)
            data.pop("director", None)
        serializer = UnderperformanceFlagSerializer(flag, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data.get("status")
        if new_status == UnderperformanceFlag.Status.RESOLVED and flag.status != new_status:
            serializer.save(resolved_at=timezone.now())
        elif new_status and new_status != UnderperformanceFlag.Status.RESOLVED:
            serializer.save(resolved_at=None)
        else:
            serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class AwardImageEndpoint(BaseAPIView):
    """Award/trophy pictures for the Employee of the Month spotlight, stored in the S3 bucket (MinIO)."""

    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        images = AwardImage.objects.filter(workspace__slug=slug).select_related("workspace")
        return Response(AwardImageSerializer(images, many=True).data, status=status.HTTP_200_OK)

    def post(self, request, slug):
        """
        Create an award picture. With `name`/`type`/`size` it also returns a presigned upload for the file;
        call PATCH with `is_uploaded: true` once the upload finishes. Without them, `image_url` is used.
        """
        require_spotlight_manager(request.user, slug)
        workspace = get_workspace(slug)
        serializer = AwardImageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        upload_data = None
        asset = None
        if request.data.get("name"):
            file_type = request.data.get("type", "image/jpeg")
            if file_type not in ALLOWED_IMAGE_TYPES:
                return Response(
                    {"error": "Invalid file type. Only JPEG, PNG, WebP, JPG and GIF files are allowed."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            name = sanitize_filename(request.data.get("name")) or "award"
            try:
                size = int(request.data.get("size", settings.FILE_SIZE_LIMIT))
            except (TypeError, ValueError):
                return Response({"error": "Size must be a number."}, status=status.HTTP_400_BAD_REQUEST)
            if size < 0:
                return Response({"error": "Size can't be negative."}, status=status.HTTP_400_BAD_REQUEST)
            size_limit = min(settings.FILE_SIZE_LIMIT, size)
            asset_key = f"{workspace.id}/{uuid.uuid4().hex}-{name}"
            asset = FileAsset.objects.create(
                attributes={"name": name, "type": file_type, "size": size_limit},
                asset=asset_key,
                size=size_limit,
                workspace=workspace,
                created_by=request.user,
                entity_type=AWARD_IMAGE_ENTITY_TYPE,
            )
            upload_data = S3Storage(request=request).generate_presigned_post(
                object_name=asset_key, file_type=file_type, file_size=size_limit
            )
        elif not request.data.get("image_url"):
            return Response({"error": "Upload a picture or provide an image link."}, status=status.HTTP_400_BAD_REQUEST)

        image = serializer.save(workspace=workspace, asset=asset, is_active=asset is None)
        if asset:
            asset.entity_identifier = str(image.id)
            asset.save(update_fields=["entity_identifier"])
        return Response(
            {"award_image": AwardImageSerializer(image).data, "upload_data": upload_data},
            status=status.HTTP_201_CREATED,
        )

    def patch(self, request, slug, pk):
        require_spotlight_manager(request.user, slug)
        image = get_object_or_404(AwardImage.objects.select_related("asset", "workspace"), pk=pk, workspace__slug=slug)
        if request.data.get("is_uploaded") and image.asset:
            image.asset.is_uploaded = True
            image.asset.save(update_fields=["is_uploaded"])
            if "is_active" not in request.data:
                image.is_active = True
                image.save(update_fields=["is_active"])
        serializer = AwardImageSerializer(image, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, slug, pk):
        require_spotlight_manager(request.user, slug)
        image = get_object_or_404(AwardImage.objects.select_related("asset"), pk=pk, workspace__slug=slug)
        if image.asset:
            image.asset.is_deleted = True
            image.asset.deleted_at = timezone.now()
            image.asset.save(update_fields=["is_deleted", "deleted_at"])
        image.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AwardImageFileEndpoint(BaseAPIView):
    def get(self, request, slug, pk):
        require_workspace_member(request.user, slug)
        image = get_object_or_404(AwardImage.objects.select_related("asset"), pk=pk, workspace__slug=slug)
        if not image.asset or not image.asset.is_uploaded:
            if image.image_url:
                return HttpResponseRedirect(image.image_url)
            return Response({"error": "The picture has not been uploaded."}, status=status.HTTP_404_NOT_FOUND)
        signed_url = S3Storage(request=request).generate_presigned_url(object_name=image.asset.asset.name)
        return HttpResponseRedirect(signed_url)


class LeaderboardEndpoint(BaseAPIView):
    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        if not can_view_all_scores(request.user, slug):
            raise PermissionDenied("The leaderboard is for the workspace's members and admins.")
        workspace = get_workspace(slug)
        setting = get_or_create_settings(workspace)
        month = parse_month(request.GET.get("month"))
        try:
            limit = int(request.GET.get("limit") or setting.leaderboard_size)
        except ValueError:
            limit = setting.leaderboard_size
        limit = max(1, min(limit, 50))
        return Response(
            {"month": month.isoformat(), "results": build_leaderboard(workspace.id, month, limit=limit)},
            status=status.HTTP_200_OK,
        )


class EmployeeOfTheMonthEndpoint(BaseAPIView):
    """Everything the dashboard spotlight needs in one call."""

    def get(self, request, slug):
        require_workspace_member(request.user, slug)
        workspace = get_workspace(slug)
        setting = get_or_create_settings(workspace)
        today = timezone.localdate()

        winner, winner_period, is_provisional = employee_of_the_month(workspace.id, today)
        images = AwardImage.objects.filter(workspace=workspace, is_active=True).select_related("workspace")[
            : setting.award_display_count
        ]
        is_lead_or_admin = is_any_lead_or_admin(request.user, slug)
        open_flags = None
        if is_lead_or_admin:
            flags = UnderperformanceFlag.objects.filter(workspace=workspace).exclude(
                status=UnderperformanceFlag.Status.RESOLVED
            )
            if not is_workspace_admin(request.user, slug):
                flags = flags.filter(Q(team_lead=request.user) | Q(director=request.user))
            open_flags = flags.count()

        return Response(
            {
                "is_enabled": setting.is_spotlight_enabled,
                "award_display_count": setting.award_display_count,
                "leaderboard_size": setting.leaderboard_size,
                "award_images": AwardImageSerializer(images, many=True).data,
                "employee_of_the_month": winner,
                "winner_period": winner_period.isoformat(),
                "is_provisional": is_provisional,
                "month": month_bounds(today)[0].isoformat(),
                "leaderboard": build_leaderboard(workspace.id, today, limit=setting.leaderboard_size),
                "open_flag_count": open_flags,
            },
            status=status.HTTP_200_OK,
        )
