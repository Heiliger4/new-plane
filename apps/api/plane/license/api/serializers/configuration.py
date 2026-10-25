from .base import BaseSerializer
from plane.license.models import InstanceConfiguration
from plane.license.utils.encryption import decrypt_data


SECRET_PLACEHOLDER = "********"


class InstanceConfigurationSerializer(BaseSerializer):
    class Meta:
        model = InstanceConfiguration
        fields = "__all__"

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Secrets never leave the server: Super Admin sees whether one is set, not its value. Saving the placeholder
        # back keeps the stored secret (see InstanceConfigurationEndpoint.patch).
        if instance.is_encrypted:
            data["value"] = SECRET_PLACEHOLDER if instance.value and decrypt_data(instance.value) else ""

        return data
