import base64
import hashlib
from django.conf import settings
from cryptography.fernet import Fernet

from plane.utils.crypto import is_sealed, seal, unseal_text
from plane.utils.exception_logger import log_exception


def derive_key(secret_key):
    # The key older values were encrypted with (kept to read them; new values use plane.utils.crypto)
    dk = hashlib.pbkdf2_hmac("sha256", secret_key.encode(), b"salt", 100000)
    return base64.urlsafe_b64encode(dk)


# Encrypt data
CONTEXT = "plane:encrypt_data"


def encrypt_data(data):
    """Encrypt a string for storage (AES-256-GCM, see plane.utils.crypto). "" stays ""."""
    if not data:
        return ""
    return seal(data, CONTEXT)


def decrypt_data(encrypted_data):
    """
    Decrypt a stored string: values sealed with the key ring, or older ones encrypted with the SECRET_KEY-derived
    Fernet key. Returns "" (and logs) when it can't be decrypted; callers for whom an empty value would be unsafe
    must check for that (two-factor does).
    """
    if not encrypted_data:
        return ""
    try:
        if is_sealed(encrypted_data):
            return unseal_text(encrypted_data, CONTEXT)
        cipher_suite = Fernet(derive_key(settings.SECRET_KEY))
        return cipher_suite.decrypt(encrypted_data.encode()).decode()
    except Exception as e:
        log_exception(e)
        return ""
