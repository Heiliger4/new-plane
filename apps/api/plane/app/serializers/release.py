# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import Label, ProjectMember, ProjectRelease

from .base import BaseSerializer
from .project_team import sanitize_html_field


class ProjectReleaseWriteSerializer(BaseSerializer):
    lead_id = serializers.UUIDField(required=False, allow_null=True)
    label_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)

    class Meta:
        model = ProjectRelease
        fields = [
            "id",
            "name",
            "description_html",
            "status",
            "tag",
            "target_date",
            "actual_date",
            "sort_order",
            "lead_id",
            "label_ids",
        ]
        read_only_fields = ["id"]

    def validate_name(self, value):
        name = (value or "").strip()
        if not name:
            raise serializers.ValidationError("Release name is required.")

        queryset = ProjectRelease.objects.filter(project_id=self.context["project_id"], name__iexact=name)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A release with this name already exists in this project.")
        return name

    def validate_tag(self, value):
        return (value or "").strip()

    def validate_description_html(self, value):
        return sanitize_html_field(value)

    def validate_lead_id(self, value):
        if value is None:
            return value
        is_member = ProjectMember.objects.filter(
            project_id=self.context["project_id"], member_id=value, is_active=True, member__is_bot=False
        ).exists()
        if not is_member:
            raise serializers.ValidationError("The release lead must be an active member of this project.")
        return value

    def validate_label_ids(self, value):
        unique_ids = list(dict.fromkeys(str(label_id) for label_id in value))
        found = Label.objects.filter(project_id=self.context["project_id"], id__in=unique_ids).count()
        if found != len(unique_ids):
            raise serializers.ValidationError("Every label must belong to this project.")
        return unique_ids


class ProjectReleaseChangelogSerializer(BaseSerializer):
    class Meta:
        model = ProjectRelease
        fields = ["id", "changelog_html", "updated_at"]
        read_only_fields = ["id", "updated_at"]

    def validate_changelog_html(self, value):
        return sanitize_html_field(value) or "<p></p>"
