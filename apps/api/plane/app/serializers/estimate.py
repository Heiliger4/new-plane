# Module imports
from .base import BaseSerializer

from plane.db.models import Estimate, EstimatePoint
from plane.utils.estimate_scale import current_points, level_points, percentage

from rest_framework import serializers


class EstimateSerializer(BaseSerializer):
    class Meta:
        model = Estimate
        fields = "__all__"
        read_only_fields = ["workspace", "project"]


class EstimatePointSerializer(BaseSerializer):
    # What the level is worth today on the workspace estimate scale (plane.utils.estimate_scale)
    kpi_points = serializers.SerializerMethodField()
    kpi_percentage = serializers.SerializerMethodField()

    def scale_points(self, point):
        cache = self.context.setdefault("_estimate_scale_points", {}) if isinstance(self.context, dict) else {}
        if point.workspace_id not in cache:
            cache[point.workspace_id] = current_points(point.workspace_id)
        return cache[point.workspace_id]

    def get_kpi_points(self, point):
        return level_points(self.scale_points(point), point.key)

    def get_kpi_percentage(self, point):
        return percentage(self.scale_points(point), point.key)

    def validate(self, data):
        if not data:
            raise serializers.ValidationError("Estimate points are required")
        value = data.get("value")
        if value and len(value) > 20:
            raise serializers.ValidationError("Value can't be more than 20 characters")
        return data

    class Meta:
        model = EstimatePoint
        fields = "__all__"
        read_only_fields = ["estimate", "workspace", "project"]


class EstimateReadSerializer(BaseSerializer):
    points = EstimatePointSerializer(read_only=True, many=True)

    class Meta:
        model = Estimate
        fields = "__all__"
        read_only_fields = ["points", "name", "description"]


class WorkspaceEstimateSerializer(BaseSerializer):
    points = EstimatePointSerializer(read_only=True, many=True)

    class Meta:
        model = Estimate
        fields = "__all__"
        read_only_fields = ["points", "name", "description"]
