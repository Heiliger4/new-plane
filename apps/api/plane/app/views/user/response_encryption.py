"""
Keys for encrypted API responses (X-Encrypt-Response: true). Each person manages their own: a key is shown once,
when it is created, and can be revoked at any time. Works with a browser session or an API key, so a client like
Postman can set itself up.
"""

# Python imports
import base64
import secrets

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.middleware.api_authentication import APIKeyAuthentication
from plane.authentication.session import BaseSessionAuthentication
from plane.db.models import ResponseEncryptionKey
from plane.middleware.response_encryption import ALGORITHM, KEY_ID_PATTERN
from plane.utils.activity_log import record_account_event

from ..base import BaseAPIView

MAX_ACTIVE_KEYS = 5


def _describe(record):
    return {
        "key_id": record.key_id,
        "label": record.label,
        "algorithm": ALGORITHM,
        "created_at": record.created_at,
        "last_used_at": record.last_used_at,
        "revoked_at": record.revoked_at,
    }


class ResponseEncryptionKeyEndpoint(BaseAPIView):
    authentication_classes = [BaseSessionAuthentication, APIKeyAuthentication]

    def get(self, request):
        records = ResponseEncryptionKey.objects.filter(user=request.user).order_by("-created_at")
        return Response([_describe(record) for record in records], status=status.HTTP_200_OK)

    def post(self, request):
        active = ResponseEncryptionKey.objects.filter(user=request.user, revoked_at__isnull=True)
        if active.count() >= MAX_ACTIVE_KEYS:
            return Response(
                {
                    "error": f"You already have {MAX_ACTIVE_KEYS} active keys. Revoke one first.",
                    "code": "TOO_MANY_ENCRYPTION_KEYS",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        label = str(request.data.get("label") or "").strip()[:100]
        key = base64.b64encode(secrets.token_bytes(32)).decode()
        record = ResponseEncryptionKey.objects.create(
            user=request.user, key_id=f"rek_{secrets.token_hex(16)}", label=label, key=key
        )
        record_account_event(request.user, "response-key-created", request, {"key_id": record.key_id})
        # the only time the key is shown
        return Response({**_describe(record), "key": key}, status=status.HTTP_201_CREATED)

    def delete(self, request, key_id):
        if not KEY_ID_PATTERN.match(key_id or ""):
            return Response({"error": "Invalid key id"}, status=status.HTTP_400_BAD_REQUEST)
        record = ResponseEncryptionKey.objects.filter(user=request.user, key_id=key_id).first()
        if record is None:
            return Response({"error": "Key not found"}, status=status.HTTP_404_NOT_FOUND)
        if record.revoked_at is None:
            record.revoked_at = timezone.now()
            record.save(update_fields=["revoked_at"])
            record_account_event(request.user, "response-key-revoked", request, {"key_id": record.key_id})
        return Response(status=status.HTTP_204_NO_CONTENT)
