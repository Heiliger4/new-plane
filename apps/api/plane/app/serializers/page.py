# Third party imports
from rest_framework import serializers
import base64
import re

# Module imports
from .base import BaseSerializer
from plane.utils.content_validator import (
    validate_binary_data,
    validate_html_content,
)
from plane.db.models import (
    Page,
    PageLabel,
    Label,
    ProjectPage,
    Project,
    PageVersion,
)


# a header or footer image: a small PNG or JPEG drawn into the page's margins and its PDF
HEADER_IMAGE = re.compile(r"^data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+$")
MAX_HEADER_IMAGE_LENGTH = 400_000
HEADER_TEXT_FIELDS = ("left_text", "right_text", "footer_text")
MAX_COVER_PAGES = 20
# how high a header image is drawn, in points
MIN_IMAGE_SIZE, MAX_IMAGE_SIZE = 12, 72


def validate_page_view_props(value):
    """
    A page's display settings. Its header and footer (view_props.header_footer) are checked: images only as small
    PNG or JPEG data (nothing that can run), texts short, cover pages a small number.
    """
    if not isinstance(value, dict):
        raise serializers.ValidationError("view_props must be an object.")
    header_footer = value.get("header_footer")
    if header_footer is None:
        return value
    if not isinstance(header_footer, dict):
        raise serializers.ValidationError({"header_footer": "Must be an object."})
    for side in ("left_image", "right_image"):
        image = header_footer.get(side)
        if image is None:
            continue
        if not isinstance(image, str) or len(image) > MAX_HEADER_IMAGE_LENGTH or not HEADER_IMAGE.match(image):
            raise serializers.ValidationError({"header_footer": "Header images must be small PNG or JPEG images."})
    for field in HEADER_TEXT_FIELDS:
        text = header_footer.get(field, "")
        if not isinstance(text, str) or len(text) > 200:
            raise serializers.ValidationError({"header_footer": f"{field} must be text of up to 200 characters."})
    cover_pages = header_footer.get("cover_pages", 0)
    if not isinstance(cover_pages, int) or isinstance(cover_pages, bool) or not 0 <= cover_pages <= MAX_COVER_PAGES:
        raise serializers.ValidationError({"header_footer": f"Cover pages must be 0 to {MAX_COVER_PAGES}."})
    for size_field in ("left_image_size", "right_image_size"):
        size = header_footer.get(size_field)
        if size is None:
            continue
        if not isinstance(size, int) or isinstance(size, bool) or not MIN_IMAGE_SIZE <= size <= MAX_IMAGE_SIZE:
            raise serializers.ValidationError(
                {"header_footer": f"Header image sizes must be {MIN_IMAGE_SIZE} to {MAX_IMAGE_SIZE}."}
            )
    for flag in ("divider", "page_numbers", "hide_on_cover"):
        if not isinstance(header_footer.get(flag, False), bool):
            raise serializers.ValidationError({"header_footer": f"{flag} must be true or false."})
    return value


class PageSerializer(BaseSerializer):
    is_favorite = serializers.BooleanField(read_only=True)
    labels = serializers.ListField(
        child=serializers.PrimaryKeyRelatedField(queryset=Label.objects.all()),
        write_only=True,
        required=False,
    )
    # Many to many
    label_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    project_ids = serializers.ListField(child=serializers.UUIDField(), required=False)

    class Meta:
        model = Page
        fields = [
            "id",
            "name",
            "owned_by",
            "access",
            "color",
            "labels",
            "parent",
            "is_favorite",
            "is_locked",
            "shared_can_edit",
            "archived_at",
            "workspace",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
            "view_props",
            "logo_props",
            "label_ids",
            "project_ids",
        ]
        # shared_can_edit changes only through the share endpoint
        read_only_fields = ["workspace", "owned_by", "shared_can_edit"]

    def validate_view_props(self, value):
        return validate_page_view_props(value)

    def create(self, validated_data):
        labels = validated_data.pop("labels", None)
        project_id = self.context["project_id"]
        owned_by_id = self.context["owned_by_id"]
        description_json = self.context["description_json"]
        description_binary = self.context["description_binary"]
        description_html = self.context["description_html"]

        # Get the workspace id from the project
        project = Project.objects.get(pk=project_id)

        # Create the page
        page = Page.objects.create(
            **validated_data,
            description_json=description_json,
            description_binary=description_binary,
            description_html=description_html,
            owned_by_id=owned_by_id,
            workspace_id=project.workspace_id,
        )

        # Create the project page
        ProjectPage.objects.create(
            workspace_id=page.workspace_id,
            project_id=project_id,
            page_id=page.id,
            created_by_id=page.created_by_id,
            updated_by_id=page.updated_by_id,
        )

        # Create page labels
        if labels is not None:
            PageLabel.objects.bulk_create(
                [
                    PageLabel(
                        label=label,
                        page=page,
                        workspace_id=page.workspace_id,
                        created_by_id=page.created_by_id,
                        updated_by_id=page.updated_by_id,
                    )
                    for label in labels
                ],
                batch_size=10,
            )
        return page

    def update(self, instance, validated_data):
        labels = validated_data.pop("labels", None)
        if labels is not None:
            PageLabel.objects.filter(page=instance).delete()
            PageLabel.objects.bulk_create(
                [
                    PageLabel(
                        label=label,
                        page=instance,
                        workspace_id=instance.workspace_id,
                        created_by_id=instance.created_by_id,
                        updated_by_id=instance.updated_by_id,
                    )
                    for label in labels
                ],
                batch_size=10,
            )

        return super().update(instance, validated_data)


class PageDetailSerializer(PageSerializer):
    description_html = serializers.CharField()

    class Meta(PageSerializer.Meta):
        fields = PageSerializer.Meta.fields + ["description_html"]


class PageVersionSerializer(BaseSerializer):
    class Meta:
        model = PageVersion
        fields = [
            "id",
            "workspace",
            "page",
            "last_saved_at",
            "owned_by",
            "is_committed",
            "message",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = ["workspace", "page"]


class PageVersionDetailSerializer(BaseSerializer):
    class Meta:
        model = PageVersion
        fields = [
            "id",
            "workspace",
            "page",
            "last_saved_at",
            "description_binary",
            "description_html",
            "description_json",
            "owned_by",
            "is_committed",
            "message",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = ["workspace", "page"]


class PageBinaryUpdateSerializer(serializers.Serializer):
    """Serializer for updating page binary description with validation"""

    description_binary = serializers.CharField(required=False, allow_blank=True)
    description_html = serializers.CharField(required=False, allow_blank=True)
    description_json = serializers.JSONField(required=False, allow_null=True)

    def validate_description_binary(self, value):
        """Validate the base64-encoded binary data"""
        if not value:
            return value

        try:
            # Decode the base64 data
            binary_data = base64.b64decode(value)

            # Validate the binary data
            is_valid, error_message = validate_binary_data(binary_data)
            if not is_valid:
                raise serializers.ValidationError(f"Invalid binary data: {error_message}")

            return binary_data
        except Exception as e:
            if isinstance(e, serializers.ValidationError):
                raise
            raise serializers.ValidationError("Failed to decode base64 data")

    def validate_description_html(self, value):
        """Validate the HTML content"""
        if not value:
            return value

        # Use the validation function from utils
        is_valid, error_message, sanitized_html = validate_html_content(value)
        if not is_valid:
            raise serializers.ValidationError(error_message)

        # Return sanitized HTML if available, otherwise return original
        return sanitized_html if sanitized_html is not None else value

    def update(self, instance, validated_data):
        """Update the page instance with validated data"""
        if "description_binary" in validated_data:
            instance.description_binary = validated_data.get("description_binary")

        if "description_html" in validated_data:
            instance.description_html = validated_data.get("description_html")

        if "description_json" in validated_data:
            instance.description_json = validated_data.get("description_json")

        instance.save()
        return instance
