# Module imports
from .base import BaseSerializer
from rest_framework import serializers

from plane.db.models import State, StateGroup


class StateSerializer(BaseSerializer):
    order = serializers.FloatField(required=False)
    # the project teamspaces whose people work in it (empty: everyone)
    team_ids = serializers.ListField(child=serializers.UUIDField(), required=False, write_only=True)

    class Meta:
        model = State
        fields = [
            "id",
            "project_id",
            "workspace_id",
            "name",
            "color",
            "group",
            "default",
            "description",
            "sequence",
            "order",
            "system_key",
            "team_ids",
        ]
        read_only_fields = ["workspace", "project", "system_key"]

    def validate(self, attrs):
        if attrs.get("group") == StateGroup.TRIAGE.value:
            raise serializers.ValidationError("Cannot create triage state")
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # list views prefetch teams; .all() then reads the prefetch instead of one query per state
        data["team_ids"] = sorted(str(team.id) for team in instance.teams.all() if team.deleted_at is None)
        return data

    def _set_teams(self, state, team_ids):
        from plane.db.models import ProjectTeam

        teams = ProjectTeam.objects.filter(pk__in=team_ids, project_id=state.project_id, deleted_at__isnull=True)
        state.teams.set(teams)

    def create(self, validated_data):
        team_ids = validated_data.pop("team_ids", None)
        state = super().create(validated_data)
        if team_ids is not None:
            self._set_teams(state, team_ids)
        return state

    def update(self, instance, validated_data):
        team_ids = validated_data.pop("team_ids", None)
        state = super().update(instance, validated_data)
        if team_ids is not None:
            self._set_teams(state, team_ids)
        return state


class StateLiteSerializer(BaseSerializer):
    class Meta:
        model = State
        fields = ["id", "name", "color", "group"]
        read_only_fields = fields
