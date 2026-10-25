# Django imports
from django.conf import settings
from django.db import models

# Module imports
from .base import BaseModel


class UserTwoFactor(BaseModel):
    """
    A person's authenticator app (Google Authenticator and the like). The secret is stored encrypted; it only
    becomes active once the person has entered a code from the app (`confirmed_at`). Recovery codes are kept
    as hashes and each works once.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="two_factor")
    secret = models.TextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # the last 30-second step a code was accepted for, so the same code can't be used twice
    last_used_step = models.BigIntegerField(null=True, blank=True)
    recovery_code_hashes = models.JSONField(default=list)

    class Meta:
        verbose_name = "User Two Factor"
        verbose_name_plural = "User Two Factors"
        db_table = "user_two_factors"

    def __str__(self):
        return f"{self.user_id} ({'on' if self.confirmed_at else 'pending'})"
