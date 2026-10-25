"""
Model fields whose values are encrypted in the database (AES-256-GCM with the key ring, see plane.utils.crypto)
and plain in Python, so the code using them doesn't change.

Values written before a field became encrypted are still read as they are; the migration that introduces the field
encrypts them, and `manage.py rotate_data_encryption` re-encrypts everything with the current key. A value that
can't be decrypted raises DecryptionError rather than quietly becoming "".
"""

# Django imports
from django.db import models

# Module imports
from plane.utils.crypto import is_sealed, seal, unseal_text


class EncryptedFieldMixin:
    def _context(self):
        return f"plane:field:{self.model._meta.db_table}.{self.attname}"

    def from_db_value(self, value, expression, connection):
        if value is None or value == "" or not is_sealed(value):
            return value
        return unseal_text(value, self._context())

    def to_python(self, value):
        if isinstance(value, str) and is_sealed(value):
            return unseal_text(value, self._context())
        return value

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "" or is_sealed(value):
            return value
        return seal(value, self._context())


class EncryptedTextField(EncryptedFieldMixin, models.TextField):
    pass


class EncryptedCharField(EncryptedFieldMixin, models.CharField):
    pass
