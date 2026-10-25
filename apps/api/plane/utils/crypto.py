"""
Encryption of application data at rest: AES-256-GCM (authenticated) with a key ring kept apart from SECRET_KEY.

Keys
    DATA_ENCRYPTION_KEYS="k2:<base64 of 32 random bytes>,k1:<base64 of 32 random bytes>"
    The first key encrypts; every key listed can decrypt, so a key can be rotated by putting a new one first and
    running `python manage.py rotate_data_encryption`, then dropping the old one. Generate a key with
    `python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"`.

    Without DATA_ENCRYPTION_KEYS a key is derived from SECRET_KEY with HKDF (key id "s1"). That keeps development
    working, but ties the data to SECRET_KEY; production should set its own keys (a warning is logged otherwise).

Format
    "enc:v1:<key id>:<base64url(12-byte nonce | ciphertext | 16-byte tag)>". Every value gets a fresh random nonce.
    A "context" string is bound to the ciphertext as associated data, so a value sealed for one purpose (say a
    webhook secret) can't be passed off as another (say an encryption key).
"""

# Python imports
import base64
import binascii
import logging
import os
import re
import secrets

# Third party imports
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# Django imports
from django.conf import settings

logger = logging.getLogger("plane")

PREFIX = "enc:v1:"
NONCE_BYTES = 12
KEY_ID = re.compile(r"^[A-Za-z0-9_-]{1,16}$")


class EncryptionConfigError(RuntimeError):
    """DATA_ENCRYPTION_KEYS is malformed."""


class DecryptionError(ValueError):
    """A value couldn't be decrypted: wrong or missing key, or the data was tampered with."""


_cache = {}


def _derived_key():
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"plane:data-encryption:v1").derive(
        settings.SECRET_KEY.encode()
    )


def keyring():
    """[(key id, key bytes)], the first one encrypting."""
    raw = os.environ.get("DATA_ENCRYPTION_KEYS", "").strip()
    cache_key = (raw, settings.SECRET_KEY)
    if cache_key in _cache:
        return _cache[cache_key]
    keys = []
    for item in [part.strip() for part in raw.split(",") if part.strip()]:
        kid, _, encoded = item.partition(":")
        if not KEY_ID.match(kid):
            raise EncryptionConfigError("DATA_ENCRYPTION_KEYS: each entry is <key id>:<base64 key>")
        try:
            key = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as error:
            raise EncryptionConfigError(f"DATA_ENCRYPTION_KEYS: key {kid} isn't valid base64") from error
        if len(key) != 32:
            raise EncryptionConfigError(f"DATA_ENCRYPTION_KEYS: key {kid} must be 32 bytes (AES-256)")
        keys.append((kid, key))
    if not keys:
        if not settings.DEBUG:
            logger.warning(
                "DATA_ENCRYPTION_KEYS is not set: data at rest is encrypted with a key derived from SECRET_KEY. "
                "Set dedicated keys for production."
            )
        keys = [("s1", _derived_key())]
    _cache.clear()
    _cache[cache_key] = keys
    return keys


def current_key_id():
    return keyring()[0][0]


def is_sealed(value):
    return isinstance(value, str) and value.startswith(PREFIX)


def seal(plaintext, context=""):
    """Encrypt `plaintext` (str or bytes) with the current key; returns the sealed string."""
    if isinstance(plaintext, str):
        plaintext = plaintext.encode()
    kid, key = keyring()[0]
    nonce = secrets.token_bytes(NONCE_BYTES)
    sealed = AESGCM(key).encrypt(nonce, plaintext, f"{kid}|{context}".encode())
    return f"{PREFIX}{kid}:{base64.urlsafe_b64encode(nonce + sealed).decode().rstrip('=')}"


def unseal(value, context=""):
    """Decrypt a sealed string to bytes. Raises DecryptionError if it can't be (never returns garbage or "")."""
    if not is_sealed(value):
        raise DecryptionError("Not an encrypted value")
    kid, _, payload = value[len(PREFIX) :].partition(":")
    keys = dict(keyring())
    if kid not in keys:
        raise DecryptionError(f"Unknown encryption key id {kid!r}")
    try:
        blob = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
    except (binascii.Error, ValueError) as error:
        raise DecryptionError("Malformed encrypted value") from error
    if len(blob) < NONCE_BYTES + 16:
        raise DecryptionError("Malformed encrypted value")
    try:
        return AESGCM(keys[kid]).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], f"{kid}|{context}".encode())
    except InvalidTag as error:
        raise DecryptionError("The value was tampered with or the key is wrong") from error


def unseal_text(value, context=""):
    return unseal(value, context).decode()


def needs_rotation(value):
    """Sealed with a key other than the current one."""
    return is_sealed(value) and value[len(PREFIX) :].partition(":")[0] != current_key_id()
