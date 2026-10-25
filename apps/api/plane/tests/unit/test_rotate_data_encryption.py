"""Key rotation: everything encrypted at rest moves to the newest key, nothing undecryptable is overwritten."""

import base64
import os
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection

from plane.db.models import UserTwoFactor, Webhook
from plane.license.utils.encryption import decrypt_data, encrypt_data

OLD = "old1:" + base64.b64encode(os.urandom(32)).decode()
NEW = "new1:" + base64.b64encode(os.urandom(32)).decode()


def raw(model, pk, field):
    """The stored value, read without the field decrypting it."""
    column, table = model._meta.get_field(field).column, model._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(f'SELECT "{column}" FROM "{table}" WHERE id = %s', [pk])  # nosec B608 - names from the model
        return cursor.fetchone()[0]


def rotate(**options):
    out, err = StringIO(), StringIO()
    call_command("rotate_data_encryption", stdout=out, stderr=err, **options)
    return out.getvalue(), err.getvalue()


@pytest.fixture
def encrypted(db, monkeypatch, workspace, create_user):
    monkeypatch.setenv("DATA_ENCRYPTION_KEYS", OLD)
    hook = Webhook.objects.create(workspace=workspace, url="https://hooks.example.com/rotate", issue=True)
    secret = Webhook.objects.get(pk=hook.pk).secret_key
    two_factor = UserTwoFactor.objects.create(user=create_user, secret=encrypt_data("JBSWY3DPEHPK3PXP"))
    monkeypatch.setenv("DATA_ENCRYPTION_KEYS", f"{NEW},{OLD}")
    return hook, secret, two_factor


@pytest.mark.unit
class TestRotation:
    @pytest.mark.django_db
    def test_values_move_to_the_new_key_and_still_decrypt(self, encrypted):
        hook, secret, two_factor = encrypted
        assert raw(Webhook, hook.pk, "secret_key").startswith("enc:v1:old1:")
        out, _ = rotate()
        assert "Current key: new1" in out
        assert raw(Webhook, hook.pk, "secret_key").startswith("enc:v1:new1:")
        assert raw(UserTwoFactor, two_factor.pk, "secret").startswith("enc:v1:new1:")
        assert Webhook.objects.get(pk=hook.pk).secret_key == secret
        assert decrypt_data(raw(UserTwoFactor, two_factor.pk, "secret")) == "JBSWY3DPEHPK3PXP"
        # secrets never reach the output
        assert secret not in out and "JBSWY3DPEHPK3PXP" not in out

    @pytest.mark.django_db
    def test_a_second_run_has_nothing_to_do(self, encrypted):
        rotate()
        out, _ = rotate()
        assert "0 values re-encrypted; 0 failures" in out

    @pytest.mark.django_db
    def test_dry_run_changes_nothing(self, encrypted):
        hook, _, two_factor = encrypted
        before = raw(Webhook, hook.pk, "secret_key"), raw(UserTwoFactor, two_factor.pk, "secret")
        out, _ = rotate(dry_run=True)
        assert "would be re-encrypted" in out
        assert (raw(Webhook, hook.pk, "secret_key"), raw(UserTwoFactor, two_factor.pk, "secret")) == before

    @pytest.mark.django_db
    def test_undecryptable_values_are_reported_not_overwritten(self, encrypted, monkeypatch):
        _, _, two_factor = encrypted
        UserTwoFactor.objects.filter(pk=two_factor.pk).update(secret="not-a-real-ciphertext")
        Webhook.objects.all().delete()
        with pytest.raises(SystemExit):
            rotate()
        assert raw(UserTwoFactor, two_factor.pk, "secret") == "not-a-real-ciphertext"
