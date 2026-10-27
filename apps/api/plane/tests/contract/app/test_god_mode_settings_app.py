"""
Super Admin settings: secrets never leave the server, the placeholder keeps them, email settings and the test
email.
"""

import uuid
from smtplib import (
    SMTPAuthenticationError,
    SMTPConnectError,
    SMTPRecipientsRefused,
    SMTPSenderRefused,
    SMTPServerDisconnected,
)
from unittest import mock

import pytest
from django.core.cache import cache
from django.core.mail import BadHeaderError
from django.utils import timezone
from rest_framework.test import APIClient

from plane.license.api.serializers.configuration import SECRET_PLACEHOLDER
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration
from plane.license.utils.encryption import decrypt_data, encrypt_data

URL = "/api/instances/configurations/"


@pytest.fixture
def admin(db, create_user):
    cache.clear()  # the settings listing is cached
    Instance.objects.all().delete()
    instance = Instance.objects.create(
        instance_name="T", instance_id=uuid.uuid4().hex, current_version="1", last_checked_at=timezone.now()
    )
    InstanceAdmin.objects.create(user=create_user, instance=instance, role=20)
    InstanceConfiguration.objects.all().delete()
    InstanceConfiguration.objects.create(
        key="EMAIL_HOST_PASSWORD", value=encrypt_data("smtp-secret-123"), is_encrypted=True, category="SMTP"
    )
    InstanceConfiguration.objects.create(key="GITHUB_CLIENT_SECRET", value="", is_encrypted=True, category="GITHUB")
    InstanceConfiguration.objects.create(key="EMAIL_HOST", value="smtp.example.com", category="SMTP")
    InstanceConfiguration.objects.create(key="ENABLE_SMTP", value="1", category="SMTP")
    client = APIClient()
    client.force_authenticate(user=create_user)
    yield client
    cache.clear()


def stored(key):
    configuration = InstanceConfiguration.objects.get(key=key)
    return decrypt_data(configuration.value) if configuration.is_encrypted else configuration.value


def listed(client):
    return {row["key"]: row["value"] for row in client.get(URL).data}


@pytest.mark.contract
class TestSecrets:
    @pytest.mark.django_db
    def test_secrets_are_never_sent(self, admin):
        values = listed(admin)
        assert values["EMAIL_HOST_PASSWORD"] == SECRET_PLACEHOLDER  # set, but not shown
        assert values["GITHUB_CLIENT_SECRET"] == ""  # not set
        assert values["EMAIL_HOST"] == "smtp.example.com"
        assert "smtp-secret-123" not in str(admin.get(URL).content)

    @pytest.mark.django_db
    def test_saving_the_placeholder_keeps_the_secret(self, admin):
        response = admin.patch(
            URL, {"EMAIL_HOST": "mail.example.com", "EMAIL_HOST_PASSWORD": SECRET_PLACEHOLDER}, format="json"
        )
        assert response.status_code == 200
        assert "smtp-secret-123" not in str(response.content)
        assert stored("EMAIL_HOST_PASSWORD") == "smtp-secret-123"
        assert stored("EMAIL_HOST") == "mail.example.com"

    @pytest.mark.django_db
    def test_a_new_secret_replaces_it_and_empty_clears_it(self, admin):
        admin.patch(URL, {"EMAIL_HOST_PASSWORD": " new-secret "}, format="json")
        assert stored("EMAIL_HOST_PASSWORD") == "new-secret"
        assert InstanceConfiguration.objects.get(key="EMAIL_HOST_PASSWORD").value.startswith("enc:v1:")
        admin.patch(URL, {"EMAIL_HOST_PASSWORD": None}, format="json")
        assert stored("EMAIL_HOST_PASSWORD") == ""

    @pytest.mark.django_db
    def test_only_instance_admins(self, admin, db):
        uid = uuid.uuid4().hex[:6]
        from plane.db.models import User

        other = User.objects.create(email=f"n-{uid}@eaglelionsystems.com", username=f"n_{uid}")
        client = APIClient()
        client.force_authenticate(user=other)
        assert client.get(URL).status_code == 403
        assert client.patch(URL, {"EMAIL_HOST": "evil"}, format="json").status_code == 403
        assert client.post("/api/instances/email-credentials-check/", {"receiver_email": "a@b.c"}).status_code == 403
        assert APIClient().get(URL).status_code in (401, 403)


@pytest.mark.contract
class TestEmailSettings:
    @pytest.mark.django_db
    def test_turning_email_off_clears_the_settings(self, admin):
        assert admin.delete(f"{URL}disable-email-feature/").status_code == 200
        assert stored("ENABLE_SMTP") == "0"
        assert InstanceConfiguration.objects.get(key="EMAIL_HOST").value == ""

    def check(self, admin, **send):
        settings = ("smtp.example.com", "user", "pw", "587", "1", "0", "noreply@eaglelion.local")
        with mock.patch("plane.license.api.views.configuration.get_email_configuration", return_value=settings):
            with mock.patch("plane.license.api.views.configuration.EmailMultiAlternatives.send", **send):
                return admin.post("/api/instances/email-credentials-check/", {"receiver_email": "ops@eaglelion.local"})

    @pytest.mark.django_db
    def test_test_email(self, admin):
        assert self.check(admin).status_code == 200
        assert admin.post("/api/instances/email-credentials-check/", {}).status_code == 400

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "error",
        [
            BadHeaderError("x"),
            SMTPAuthenticationError(535, b"no"),
            SMTPConnectError(421, b"no"),
            SMTPSenderRefused(550, b"no", "a@b.c"),
            SMTPServerDisconnected("gone"),
            SMTPRecipientsRefused({}),
            TimeoutError(),
            RuntimeError("x"),
        ],
    )
    def test_test_email_failures_are_explained(self, admin, error):
        response = self.check(admin, side_effect=error)
        assert response.status_code == 400
        assert "pw" not in str(response.data)  # the password never comes back in an error
