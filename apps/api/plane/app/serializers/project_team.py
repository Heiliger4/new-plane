# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import (
    GlobalTeam,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamComment,
    ProjectTeamMember,
    ProjectTeamActivity,
    ProjectTeamPage,
    ProjectTeamPageAccess,
    ProjectTeamUserProperties,
    ProjectTeamView,
)
from plane.db.models.project import ROLE
from plane.utils.directors import director_ids
from plane.utils.global_teams import department_member_ids
from plane.utils.kpi_framework.catalog import resolve_template
from plane.utils.content_validator import validate_html_content

from .base import BaseSerializer


def sanitize_html_field(value):
    """Sanitize user supplied HTML, raising a validation error if it cannot be cleaned."""
    if not value:
        return value
    is_valid, error_message, clean_html = validate_html_content(str(value))
    if not is_valid:
        raise serializers.ValidationError(error_message or "html content is not valid")
    return clean_html if clean_html is not None else value


def get_eligible_member_ids(project_id):
    """
    Users that can be part of a project teamspace: active, non-guest, non-bot members of the project.
    Guests are excluded on purpose so they can never gain access to team data through membership.
    """
    return {
        str(member_id)
        for member_id in ProjectMember.objects.filter(
            project_id=project_id,
            is_active=True,
            role__gte=ROLE.MEMBER.value,
            member__is_bot=False,
        ).values_list("member_id", flat=True)
    }


class ProjectTeamWriteSerializer(BaseSerializer):
    global_team_id = serializers.UUIDField(required=False)
    lead_id = serializers.UUIDField(required=False, allow_null=True)
    # a teamspace can have several leads ("lead_id", one or none, is still understood)
    lead_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)
    # directors are assigned in Settings, Directors (KPIDirectorEndpoint), never through this API
    member_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)

    class Meta:
        model = ProjectTeam
        fields = [
            "id",
            "global_team_id",
            "name",
            "description",
            "description_html",
            "logo_props",
            "sort_order",
            "lead_id",
            "lead_ids",
            "kpi_template_key",
            "member_ids",
        ]
        read_only_fields = ["id"]
        extra_kwargs = {"name": {"required": False}}

    def validate_name(self, value):
        name = (value or "").strip()
        if not name:
            raise serializers.ValidationError("Teamspace name is required.")
        if len(name) > 255:
            raise serializers.ValidationError("Teamspace name must be at most 255 characters.")

        project_id = self.context["project_id"]
        queryset = ProjectTeam.objects.filter(project_id=project_id, name__iexact=name)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A teamspace with this name already exists in this project.")
        return name

    def validate_description_html(self, value):
        return sanitize_html_field(value)

    def validate_kpi_template_key(self, value):
        project = Project.objects.filter(pk=self.context["project_id"]).values("workspace_id").first()
        template = resolve_template(project["workspace_id"], value) if project else None
        if template is None or not template.is_configured:
            raise serializers.ValidationError("Choose one of the available KPI templates.")
        return value

    def validate_logo_props(self, value):
        if value is not None and not isinstance(value, dict):
            raise serializers.ValidationError("logo_props must be an object.")
        return value or {}

    def validate_global_team_id(self, value):
        if self.instance is not None:
            if str(value) != str(self.instance.global_team_id):
                raise serializers.ValidationError("A teamspace can't be moved to another global teamspace.")
            return value
        project = Project.objects.filter(pk=self.context["project_id"]).values("workspace_id").first()
        global_team = (
            GlobalTeam.objects.filter(pk=value, workspace_id=project["workspace_id"]).first() if project else None
        )
        if global_team is None:
            raise serializers.ValidationError("Choose one of the workspace's global teamspaces.")
        if ProjectTeam.objects.filter(project_id=self.context["project_id"], global_team=global_team).exists():
            raise serializers.ValidationError(f"{global_team.name} is already enabled in this project.")
        self.context["global_team"] = global_team
        return value

    def validate(self, attrs):
        if self.instance is None:
            # project teamspaces only come from the global teamspaces, and take their name
            global_team = self.context.get("global_team")
            if global_team is None:
                raise serializers.ValidationError({"global_team_id": "Choose a global teamspace to enable."})
            attrs["name"] = global_team.name
            attrs["global_team"] = global_team
            # the KPI template is set on the global teamspace
            attrs["kpi_template_key"] = global_team.kpi_template_key
            attrs.pop("global_team_id", None)
        else:
            attrs.pop("global_team_id", None)
            if self.instance.global_team_id:
                # the name and the KPI template follow the global teamspace
                attrs.pop("name", None)
                attrs.pop("kpi_template_key", None)

        if attrs.get("member_ids") is not None:
            raise serializers.ValidationError(
                {
                    "member_ids": "A teamspace's members are the project's members in its department. "
                    "Add people in Project settings, Members."
                }
            )
        attrs.pop("member_ids", None)

        if "lead_ids" in attrs:
            leads = list(dict.fromkeys(str(lead_id) for lead_id in attrs["lead_ids"]))
        elif "lead_id" in attrs:
            leads = [str(attrs["lead_id"])] if attrs["lead_id"] else []
        else:
            leads = None
        attrs.pop("lead_id", None)
        if leads is not None:
            attrs["lead_ids"] = leads
        if leads:
            global_team = attrs.get("global_team") or (self.instance.global_team if self.instance else None)
            if global_team is not None:
                project_id = self.context["project_id"]
                directors = director_ids(Project.objects.get(pk=project_id).workspace_id)
                member_ids = department_member_ids(project_id, global_team.id, directors)
            else:
                # a teamspace from before the global teams: the lead comes from its current members
                member_ids = {
                    str(member_id)
                    for member_id in ProjectTeamMember.objects.filter(team=self.instance).values_list(
                        "member_id", flat=True
                    )
                }
            if any(lead_id not in member_ids for lead_id in leads):
                department = global_team.name if global_team is not None else "this teamspace"
                raise serializers.ValidationError(
                    {"lead_ids": f"Leads must be this teamspace's members: the project's members in {department}."}
                )
        return attrs


class ProjectTeamUserPropertiesSerializer(BaseSerializer):
    class Meta:
        model = ProjectTeamUserProperties
        fields = [
            "id",
            "team",
            "user",
            "filters",
            "display_filters",
            "display_properties",
            "rich_filters",
        ]
        read_only_fields = ["id", "team", "user"]


class ProjectTeamCommentSerializer(BaseSerializer):
    class Meta:
        model = ProjectTeamComment
        fields = [
            "id",
            "team",
            "project",
            "workspace",
            "actor",
            "comment_html",
            "comment_stripped",
            "edited_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "team",
            "project",
            "workspace",
            "actor",
            "comment_stripped",
            "edited_at",
            "created_at",
            "updated_at",
        ]

    def validate_comment_html(self, value):
        clean_html = sanitize_html_field(value)
        if not clean_html or not clean_html.strip() or clean_html.strip() == "<p></p>":
            raise serializers.ValidationError("Comment cannot be empty.")
        return clean_html


class ProjectTeamActivitySerializer(BaseSerializer):
    class Meta:
        model = ProjectTeamActivity
        fields = [
            "id",
            "team",
            "actor",
            "verb",
            "field",
            "old_value",
            "new_value",
            "old_identifier",
            "new_identifier",
            "created_at",
        ]
        read_only_fields = fields


class ProjectTeamViewSerializer(BaseSerializer):
    class Meta:
        model = ProjectTeamView
        fields = [
            "id",
            "team",
            "project",
            "workspace",
            "name",
            "description",
            "rich_filters",
            "display_filters",
            "display_properties",
            "logo_props",
            "owned_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "team", "project", "workspace", "owned_by", "created_at", "updated_at"]

    def validate_name(self, value):
        name = (value or "").strip()
        if not name:
            raise serializers.ValidationError("View name is required.")
        return name

    def validate_rich_filters(self, value):
        if value is not None and not isinstance(value, dict):
            raise serializers.ValidationError("rich_filters must be an object.")
        return value or {}


class ProjectTeamPageSerializer(BaseSerializer):
    shared_user_ids = serializers.SerializerMethodField()
    is_published = serializers.BooleanField(read_only=True)

    class Meta:
        model = ProjectTeamPage
        fields = [
            "id",
            "team",
            "project",
            "workspace",
            "name",
            "description_html",
            "access_level",
            "shared_can_edit",
            "logo_props",
            "is_published",
            "shared_user_ids",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        ]
        # Sharing is changed only through the dedicated share endpoint.
        read_only_fields = [
            "id",
            "team",
            "project",
            "workspace",
            "access_level",
            "shared_can_edit",
            "is_published",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        ]

    def get_shared_user_ids(self, obj):
        return [str(member.user_id) for member in obj.page_members.all()]

    def validate_name(self, value):
        name = (value or "").strip()
        if len(name) > 255:
            raise serializers.ValidationError("Page name must be at most 255 characters.")
        return name

    def validate_description_html(self, value):
        return sanitize_html_field(value)


class ProjectTeamPageShareSerializer(serializers.Serializer):
    access_level = serializers.ChoiceField(choices=ProjectTeamPageAccess.choices)
    shared_user_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)
    # whether the people it's shared with may edit it (true) or only view it (false)
    can_edit = serializers.BooleanField(required=False)

    def validate(self, attrs):
        access_level = attrs["access_level"]
        shared_user_ids = attrs.get("shared_user_ids")
        if access_level == ProjectTeamPageAccess.SPECIFIC_USERS:
            if shared_user_ids is None:
                raise serializers.ValidationError(
                    {"shared_user_ids": "Select at least one user to share this page with."}
                )
            unique_ids = list(dict.fromkeys(str(user_id) for user_id in shared_user_ids))
            eligible_ids = get_eligible_member_ids(self.context["project_id"])
            if any(user_id not in eligible_ids for user_id in unique_ids):
                raise serializers.ValidationError(
                    {"shared_user_ids": "Pages can only be shared with active members (not guests) of this project."}
                )
            attrs["shared_user_ids"] = unique_ids
        return attrs
