# Django imports
from django.conf import settings
from django.db import models

# Module imports
from plane.db.fields import EncryptedTextField

from .base import BaseModel


class ResponseEncryptionKey(BaseModel):
    """
    A key a person's API client uses to decrypt responses it asks to be encrypted (X-Encrypt-Response: true). The
    key itself is shown once, when it is created, and kept here encrypted with the server's key ring. Revoked keys
    are never used again.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="response_encryption_keys"
    )
    # public identifier sent back with every encrypted response ("kid"), e.g. rek_3f9a...
    key_id = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=100, blank=True, default="")
    # base64 of the 32-byte AES-256 key
    key = EncryptedTextField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Response Encryption Key"
        verbose_name_plural = "Response Encryption Keys"
        db_table = "response_encryption_keys"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.user_id} {self.key_id}"
