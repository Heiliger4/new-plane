"""
Re-encrypt everything protected at rest with the current data encryption key (the first in DATA_ENCRYPTION_KEYS).

Rotation: put the new key first in DATA_ENCRYPTION_KEYS (keep the old one after it), deploy, run this command, then
remove the old key. It also moves values still encrypted with the old SECRET_KEY-derived Fernet key onto the key
ring. Values it can't decrypt are reported, never overwritten.
"""

# Django imports
from django.core.management.base import BaseCommand
from django.db import connection, transaction

# Module imports
from plane.db.models import Account, ResponseEncryptionKey, UserTwoFactor, Webhook
from plane.license.models import InstanceConfiguration
from plane.license.utils.encryption import decrypt_data, encrypt_data
from plane.utils.crypto import current_key_id, is_sealed, needs_rotation

# models whose fields encrypt themselves (EncryptedTextField / EncryptedCharField)
FIELD_ENCRYPTED = [
    (Webhook, ["secret_key"]),
    (Account, ["access_token", "refresh_token", "id_token"]),
    (ResponseEncryptionKey, ["key"]),
]


class Command(BaseCommand):
    help = "Re-encrypt data at rest with the current data encryption key"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only count what would be re-encrypted")

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        self.stdout.write(f"Current key: {current_key_id()}")
        total = 0
        failures = 0

        # encrypted fields: loading decrypts (with any key in the ring), saving encrypts with the current key
        for model, fields in FIELD_ENCRYPTED:
            manager = getattr(model, "all_objects", model.objects)
            for field in fields:
                count = 0
                for pk in self._stale_pks(model, field):
                    count += 1
                    if not dry_run:
                        try:
                            record = manager.get(pk=pk)
                            with transaction.atomic():
                                manager.filter(pk=pk).update(**{field: getattr(record, field)})
                        except Exception as error:  # noqa: BLE001 - report and carry on
                            failures += 1
                            self.stderr.write(f"{model.__name__}.{field} {pk}: {error}")
                total += count
                self.stdout.write(f"{model.__name__}.{field}: {count}")

        # values encrypted with encrypt_data(): instance settings and authenticator secrets
        for model, field, condition in (
            (InstanceConfiguration, "value", {"is_encrypted": True}),
            (UserTwoFactor, "secret", {}),
        ):
            count = 0
            for record in (
                model.objects.filter(**condition).exclude(**{field: ""}).exclude(**{f"{field}__isnull": True})
            ):
                value = getattr(record, field)
                if is_sealed(value) and not needs_rotation(value):
                    continue
                count += 1
                if dry_run:
                    continue
                plain = decrypt_data(value)
                if not plain:
                    failures += 1
                    self.stderr.write(f"{model.__name__} {record.pk}: can't be decrypted with the configured keys")
                    continue
                model.objects.filter(pk=record.pk).update(**{field: encrypt_data(plain)})
            total += count
            self.stdout.write(f"{model.__name__}.{field}: {count}")

        verb = "would be re-encrypted" if dry_run else "re-encrypted"
        self.stdout.write(self.style.SUCCESS(f"{total} values {verb}; {failures} failures"))
        if failures:
            raise SystemExit(1)

    def _stale_pks(self, model, field):
        """Rows whose value isn't encrypted yet or was encrypted with an older key (read raw, without decrypting)."""
        column = model._meta.get_field(field).column
        table = model._meta.db_table
        with connection.cursor() as cursor:
            # table and column names come from the model definitions above, never from input
            # Table and column names come from the model definitions; the value is a parameter
            # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
            cursor.execute(
                f'SELECT id, "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL AND "{column}" <> %s',  # nosec B608
                [""],
            )
            rows = cursor.fetchall()
        return [pk for pk, value in rows if not is_sealed(value) or needs_rotation(value)]
