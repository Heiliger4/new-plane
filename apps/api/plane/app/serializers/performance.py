# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import (
    AwardImage,
    CodeReviewLog,
    DeveloperPointLedger,
    DeveloperPointRule,
    IssueTimeTracking,
    IssueTimeTrackingLog,
    KPIDefinition,
    KPIEvaluation,
    KPIPerformanceLevel,
    KPIReward,
    PointTrigger,
    StateTimerConfig,
    UnderperformanceFlag,
    WorkspacePerformanceSetting,
)

from .base import BaseSerializer

LEADERBOARD_SIZES = (3, 5, 10)


class StateTimerConfigSerializer(BaseSerializer):
    class Meta:
        model = StateTimerConfig
        fields = ["id", "state", "project", "is_timer_start", "is_timer_stop", "updated_at"]
        read_only_fields = ["id", "state", "project", "updated_at"]

    def validate(self, attrs):
        is_start = attrs.get("is_timer_start", getattr(self.instance, "is_timer_start", False))
        is_stop = attrs.get("is_timer_stop", getattr(self.instance, "is_timer_stop", False))
        if is_start and is_stop:
            raise serializers.ValidationError("A state cannot both start and stop the timer.")
        return attrs


class IssueTimeTrackingSerializer(BaseSerializer):
    effective_duration_seconds = serializers.IntegerField(read_only=True)
    is_manually_overridden = serializers.BooleanField(read_only=True)
    current_automatic_duration_seconds = serializers.SerializerMethodField()

    class Meta:
        model = IssueTimeTracking
        fields = [
            "id",
            "issue",
            "project",
            "workspace",
            "auto_start_time",
            "auto_stop_time",
            "automatic_duration_seconds",
            "current_automatic_duration_seconds",
            "is_timer_running",
            "target_duration_seconds",
            "manual_duration_seconds",
            "manual_set_by",
            "manual_set_at",
            "manual_reason",
            "effective_duration_seconds",
            "is_manually_overridden",
            "updated_at",
        ]
        read_only_fields = fields

    def get_current_automatic_duration_seconds(self, obj):
        return obj.running_duration_seconds()


class TimeOverrideSerializer(serializers.Serializer):
    """Only manual and target values are writable; automatic time is derived from workflow state changes."""

    manual_duration_seconds = serializers.IntegerField(min_value=0, allow_null=True, required=False)
    manual_reason = serializers.CharField(allow_blank=True, allow_null=True, required=False, max_length=2000)
    target_duration_seconds = serializers.IntegerField(min_value=0, allow_null=True, required=False)


class IssueTimeTrackingLogSerializer(BaseSerializer):
    class Meta:
        model = IssueTimeTrackingLog
        fields = ["id", "issue", "event", "actor", "state", "old_value", "new_value", "reason", "occurred_at"]
        read_only_fields = fields


class WorkspacePerformanceSettingSerializer(BaseSerializer):
    class Meta:
        model = WorkspacePerformanceSetting
        fields = [
            "id",
            "workspace",
            "is_spotlight_enabled",
            "award_display_count",
            "leaderboard_size",
            "bug_label_names",
            "updated_at",
        ]
        read_only_fields = ["id", "workspace", "updated_at"]

    def validate_leaderboard_size(self, value):
        if value not in LEADERBOARD_SIZES:
            raise serializers.ValidationError("Leaderboard size must be 3, 5 or 10.")
        return value

    def validate_award_display_count(self, value):
        if value < 3 or value > 20:
            raise serializers.ValidationError("Show between 3 and 20 award pictures.")
        return value

    def validate_bug_label_names(self, value):
        if not isinstance(value, list) or not all(isinstance(name, str) for name in value):
            raise serializers.ValidationError("Bug labels must be a list of label names.")
        return [name.strip() for name in value if name.strip()][:50]


class KPIRewardSerializer(BaseSerializer):
    class Meta:
        model = KPIReward
        fields = ["id", "performance_level", "reward_type", "reward_value", "created_at"]
        read_only_fields = ["id", "performance_level", "created_at"]


class KPIPerformanceLevelSerializer(BaseSerializer):
    rewards = KPIRewardSerializer(many=True, read_only=True)

    class Meta:
        model = KPIPerformanceLevel
        fields = [
            "id",
            "kpi",
            "name",
            "description",
            "min_score",
            "max_score",
            "color_hex",
            "is_underperformance",
            "rewards",
        ]
        read_only_fields = ["id", "kpi", "rewards"]

    def validate(self, attrs):
        min_score = attrs.get("min_score", getattr(self.instance, "min_score", None))
        max_score = attrs.get("max_score", getattr(self.instance, "max_score", None))
        if min_score is not None and max_score is not None and max_score < min_score:
            raise serializers.ValidationError("The maximum score must not be below the minimum score.")
        return attrs


class KPIDefinitionSerializer(BaseSerializer):
    levels = KPIPerformanceLevelSerializer(many=True, read_only=True)

    class Meta:
        model = KPIDefinition
        fields = [
            "id",
            "workspace",
            "name",
            "code",
            "description",
            "metric_type",
            "target_value",
            "is_active",
            "sort_order",
            "levels",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "workspace", "levels", "created_at", "updated_at"]

    def validate_target_value(self, value):
        if value < 0:
            raise serializers.ValidationError("The target must not be negative.")
        return value

    def validate_code(self, value):
        value = value.strip().upper().replace(" ", "_")
        workspace_id = self.context.get("workspace_id")
        queryset = KPIDefinition.objects.filter(workspace_id=workspace_id, code=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A KPI with this code already exists.")
        return value


class KPIEvaluationSerializer(BaseSerializer):
    kpi_name = serializers.SerializerMethodField()

    class Meta:
        model = KPIEvaluation
        fields = [
            "id",
            "developer",
            "kpi",
            "kpi_name",
            "metric_type",
            "period_start",
            "period_end",
            "score",
            "raw_value",
            "task_count",
            "effective_time_seconds",
            "performance_level",
            "performance_level_name",
            "rewards",
            "snapshot",
            "trigger_issue",
            "evaluated_at",
        ]
        read_only_fields = fields

    def get_kpi_name(self, obj):
        return (obj.snapshot or {}).get("kpi", {}).get("name")


class DeveloperPointRuleSerializer(BaseSerializer):
    awarded_points = serializers.IntegerField(read_only=True)

    class Meta:
        model = DeveloperPointRule
        fields = [
            "id",
            "workspace",
            "name",
            "trigger_event",
            "points_delta",
            "multiplier",
            "threshold",
            "is_active",
            "awarded_points",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "workspace", "awarded_points", "created_at", "updated_at"]

    def validate_multiplier(self, value):
        if value <= 0:
            raise serializers.ValidationError("The multiplier must be greater than zero.")
        return value

    def validate(self, attrs):
        trigger = attrs.get("trigger_event", getattr(self.instance, "trigger_event", None))
        points = attrs.get("points_delta", getattr(self.instance, "points_delta", 0))
        if trigger == PointTrigger.REGRESSION_BUG_LOGGED and points > 0:
            raise serializers.ValidationError({"points_delta": "The regression penalty must deduct points."})
        threshold = attrs.get("threshold", getattr(self.instance, "threshold", None))
        if trigger == PointTrigger.TASK_COMPLETED_EARLY and threshold is not None and threshold > 100:
            raise serializers.ValidationError({"threshold": "Use a percentage between 0 and 100."})
        if trigger == PointTrigger.ON_TIME_DELIVERY_STREAK and threshold is not None and threshold < 1:
            raise serializers.ValidationError({"threshold": "The streak needs at least one work item."})
        return attrs


class DeveloperPointLedgerSerializer(BaseSerializer):
    rule_name = serializers.CharField(source="rule.name", read_only=True, default=None)

    class Meta:
        model = DeveloperPointLedger
        fields = [
            "id",
            "developer",
            "rule",
            "rule_name",
            "trigger_event",
            "points_awarded",
            "reason",
            "issue",
            "created_at",
        ]
        read_only_fields = fields


class CodeReviewLogSerializer(BaseSerializer):
    issue_name = serializers.CharField(source="issue.name", read_only=True)
    issue_sequence_id = serializers.IntegerField(source="issue.sequence_id", read_only=True)

    class Meta:
        model = CodeReviewLog
        fields = [
            "id",
            "project",
            "issue",
            "issue_name",
            "issue_sequence_id",
            "reviewer",
            "lead_or_director",
            "pull_request_url",
            "comments_count",
            "approval_status",
            "review_duration_seconds",
            "quality_score",
            "notes",
            "reviewed_at",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "issue_name",
            "issue_sequence_id",
            "created_by",
            "created_at",
            "updated_at",
        ]


class UnderperformanceFlagSerializer(BaseSerializer):
    evaluation_detail = KPIEvaluationSerializer(source="evaluation", read_only=True)

    class Meta:
        model = UnderperformanceFlag
        fields = [
            "id",
            "developer",
            "team_lead",
            "director",
            "kpi",
            "evaluation",
            "evaluation_detail",
            "status",
            "action_plan_notes",
            "improvement_target",
            "follow_up_date",
            "resolved_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "developer",
            "kpi",
            "evaluation",
            "evaluation_detail",
            "resolved_at",
            "created_at",
            "updated_at",
        ]


class AwardImageSerializer(BaseSerializer):
    display_url = serializers.SerializerMethodField()

    class Meta:
        model = AwardImage
        fields = [
            "id",
            "workspace",
            "title",
            "asset",
            "image_url",
            "display_url",
            "display_order",
            "is_active",
            "metadata",
            "created_at",
        ]
        read_only_fields = ["id", "workspace", "asset", "display_url", "created_at"]

    def get_display_url(self, obj):
        if obj.asset_id:
            return f"/api/workspaces/{obj.workspace.slug}/performance/award-images/{obj.id}/image/"
        return obj.image_url or None
