# Django imports
from django.db import transaction

# Module imports
from .base import BaseSerializer
from plane.db.models import State, StateGroup
from rest_framework import serializers


class StateSerializer(BaseSerializer):
    """
    Serializer for work item states with default state management.

    Handles state creation and updates including default state validation
    and automatic default state switching for workflow management.
    """

    def validate(self, data):
        if data.get("group", None) == StateGroup.TRIAGE.value:
            raise serializers.ValidationError("Cannot create triage state")
        return data

    # A new default state replaces the old one in the same transaction, so a refused or failed save changes nothing
    def create(self, validated_data):
        with transaction.atomic():
            if validated_data.get("default", False):
                project_id = validated_data.get("project_id") or self.context.get("project_id")
                State.objects.filter(project_id=project_id).update(default=False)
            return super().create(validated_data)

    def update(self, instance, validated_data):
        with transaction.atomic():
            if validated_data.get("default", False):
                State.objects.filter(project_id=instance.project_id).exclude(pk=instance.pk).update(default=False)
            return super().update(instance, validated_data)

    class Meta:
        model = State
        fields = "__all__"
        read_only_fields = [
            "id",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "workspace",
            "project",
            "deleted_at",
            "slug",
            "is_triage",
            "system_key",
        ]


class StateLiteSerializer(BaseSerializer):
    """
    Lightweight state serializer for minimal data transfer.

    Provides essential state information including visual properties
    and grouping data optimized for UI display and filtering.
    """

    class Meta:
        model = State
        fields = ["id", "name", "color", "group"]
        read_only_fields = fields
