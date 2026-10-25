from django.db.models import Q
from rest_framework import serializers

from plane.db.models import UserFavorite, Cycle, Module, Issue, IssueView, Page, Project


class ProjectFavoriteLiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ["id", "name", "logo_props"]


class PageFavoriteLiteSerializer(serializers.ModelSerializer):
    project_id = serializers.SerializerMethodField()

    class Meta:
        model = Page
        fields = ["id", "name", "logo_props", "project_id"]

    def get_project_id(self, obj):
        project = obj.projects.first()  # This gets the first project related to the Page
        return project.id if project else None


class CycleFavoriteLiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cycle
        fields = ["id", "name", "logo_props", "project_id"]


class ModuleFavoriteLiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Module
        fields = ["id", "name", "logo_props", "project_id"]


class ViewFavoriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = IssueView
        fields = ["id", "name", "logo_props", "project_id"]


def get_entity_model_and_serializer(entity_type):
    entity_map = {
        "cycle": (Cycle, CycleFavoriteLiteSerializer),
        "issue": (Issue, None),
        "module": (Module, ModuleFavoriteLiteSerializer),
        "view": (IssueView, ViewFavoriteSerializer),
        "page": (Page, PageFavoriteLiteSerializer),
        "project": (Project, ProjectFavoriteLiteSerializer),
        "folder": (None, None),
    }
    return entity_map.get(entity_type, (None, None))


def visible_entity(entity_type, entity_identifier, user_id, workspace_id):
    """
    The favorited thing, when the person may open it: it is in the favorite's workspace, in a project they're an
    active member of, and (for views and private pages) theirs. Anything else is None, so a favorite never shows
    the name of something elsewhere.
    """
    entity_model, _ = get_entity_model_and_serializer(entity_type)
    if entity_model is None or not entity_identifier:
        return None
    in_my_projects = {"project_projectmember__member_id": user_id, "project_projectmember__is_active": True}
    queryset = entity_model.objects.filter(pk=entity_identifier, workspace_id=workspace_id)
    if entity_type == "project":
        queryset = queryset.filter(**in_my_projects)
    elif entity_type == "page":
        queryset = queryset.filter(
            Q(access=Page.PUBLIC_ACCESS) | Q(owned_by_id=user_id),
            projects__project_projectmember__member_id=user_id,
            projects__project_projectmember__is_active=True,
        )
    else:
        queryset = queryset.filter(
            project__project_projectmember__member_id=user_id, project__project_projectmember__is_active=True
        )
        if entity_type == "view":
            queryset = queryset.filter(owned_by_id=user_id)  # views are private
    return queryset.distinct().first()


class UserFavoriteSerializer(serializers.ModelSerializer):
    entity_data = serializers.SerializerMethodField()

    class Meta:
        model = UserFavorite
        fields = [
            "id",
            "entity_type",
            "entity_identifier",
            "entity_data",
            "name",
            "is_folder",
            "sequence",
            "parent",
            "workspace_id",
            "project_id",
        ]
        read_only_fields = ["workspace", "created_by", "updated_by"]

    def get_entity_data(self, obj):
        entity_type = obj.entity_type
        entity_identifier = obj.entity_identifier

        _, entity_serializer = get_entity_model_and_serializer(entity_type)
        if entity_serializer is None:
            return None
        entity = visible_entity(entity_type, entity_identifier, obj.user_id, obj.workspace_id)
        return entity_serializer(entity).data if entity is not None else None
