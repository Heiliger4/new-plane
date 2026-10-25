"""
Optional encryption of API responses (an extra layer on top of HTTPS, never instead of it).

A signed-in client that sends `X-Encrypt-Response: true` gets its JSON responses (errors included) encrypted with
AES-256-GCM under a key it was given once by POST /api/users/me/response-encryption-keys/. Without the header, or
with `false`, responses are unchanged. See security/guides/api-response-encryption.md for the format and how to
decrypt (Postman included).

The header changes only how a response is packaged: authentication and authorization run exactly as before, and a
request that can't be encrypted (bad header, nobody signed in, no usable key) is refused before it reaches the view,
so it changes nothing.
"""

# Python imports
import base64
import json
import re
import secrets

# Third party imports
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Django imports
from django.http import HttpResponse, JsonResponse
from django.utils import timezone

REQUEST_HEADER = "X-Encrypt-Response"
KEY_ID_HEADER = "X-Encryption-Key-Id"
RESULT_HEADER = "X-Response-Encrypted"
CONTENT_TYPE = "application/vnd.eaglelion.encrypted+json"
ALGORITHM = "AES-256-GCM"
VERSION = 1
NONCE_BYTES = 12
KEY_ID_PATTERN = re.compile(r"^rek_[0-9a-f]{32}$")
# paths whose responses can be encrypted
API_PREFIX = "/api/"
# the key management endpoints answer in plain JSON, so a client can always get a key
EXCLUDED_PREFIXES = ("/api/users/me/response-encryption-keys",)
SKIPPED_HEADERS = {"content-type", "content-length", "content-encoding"}


def associated_data(key_id, status_code):
    """Bound to the ciphertext: a response can't be moved to another key or presented with another status."""
    return f"eaglelion-response-v{VERSION}|{key_id}|{status_code}"


def encrypt_payload(key, key_id, status_code, body, content_type):
    nonce = secrets.token_bytes(NONCE_BYTES)
    aad = associated_data(key_id, status_code)
    sealed = AESGCM(key).encrypt(nonce, body, aad.encode())
    return {
        "encrypted": True,
        "version": VERSION,
        "alg": ALGORITHM,
        "kid": key_id,
        "nonce": base64.b64encode(nonce).decode(),
        "ciphertext": base64.b64encode(sealed[:-16]).decode(),
        "tag": base64.b64encode(sealed[-16:]).decode(),
        "aad": aad,
        "content_type": content_type,
    }


def decrypt_payload(key, envelope):
    """The reverse of encrypt_payload (used by tests and the decrypt script). Raises InvalidTag on tampering."""
    nonce = base64.b64decode(envelope["nonce"])
    sealed = base64.b64decode(envelope["ciphertext"]) + base64.b64decode(envelope["tag"])
    return AESGCM(key).decrypt(nonce, sealed, envelope["aad"].encode())


def _plain_error(status, code, message):
    response = JsonResponse({"error": message, "code": code}, status=status)
    response[RESULT_HEADER] = "false"
    return response


class ResponseEncryptionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def _user(self, request):
        """Who is asking: an API key (X-Api-Key) or the session. Anonymous -> None."""
        api_key = request.headers.get("X-Api-Key")
        if api_key:
            from django.db.models import Q

            from plane.db.models import APIToken
            from plane.db.models.api import hash_api_token

            token = (
                APIToken.objects.filter(
                    Q(expired_at__gt=timezone.now()) | Q(expired_at__isnull=True),
                    token=hash_api_token(api_key),
                    is_active=True,
                    user__is_active=True,
                )
                .select_related("user")
                .first()
            )
            return token.user if token else None
        user = getattr(request, "user", None)
        return user if user is not None and user.is_authenticated else None

    def _key(self, request, user):
        """(key record, error response): the key asked for, or the person's newest one."""
        from plane.db.models import ResponseEncryptionKey

        keys = ResponseEncryptionKey.objects.filter(user=user, revoked_at__isnull=True)
        requested = request.headers.get(KEY_ID_HEADER)
        if requested is not None:
            requested = requested.strip()
            if not KEY_ID_PATTERN.match(requested):
                return None, _plain_error(400, "INVALID_ENCRYPTION_KEY_ID", f"{KEY_ID_HEADER} isn't a valid key id.")
            record = keys.filter(key_id=requested).first()
            if record is None:
                return None, _plain_error(
                    400, "ENCRYPTION_KEY_UNAVAILABLE", "That encryption key doesn't exist, isn't yours or was revoked."
                )
            return record, None
        record = keys.order_by("-created_at").first()
        if record is None:
            return None, _plain_error(
                400,
                "ENCRYPTION_KEY_NOT_PROVISIONED",
                "Create a key first: POST /api/users/me/response-encryption-keys/.",
            )
        return record, None

    def __call__(self, request):
        path = request.path
        if not path.startswith(API_PREFIX) or path.startswith(EXCLUDED_PREFIXES):
            return self.get_response(request)

        header = request.headers.get(REQUEST_HEADER)
        if header is None:
            return self.get_response(request)
        value = header.strip().lower()
        if value == "false":
            response = self.get_response(request)
            response[RESULT_HEADER] = "false"
            return response
        if value != "true":
            return _plain_error(400, "INVALID_ENCRYPT_RESPONSE_HEADER", f"{REQUEST_HEADER} must be 'true' or 'false'.")

        # everything that could stop the response being encrypted is checked before the request is handled
        user = self._user(request)
        if user is None:
            return _plain_error(
                401, "ENCRYPTION_REQUIRES_AUTHENTICATION", "Sign in or send an API key to get encrypted responses."
            )
        record, error = self._key(request, user)
        if error is not None:
            return error

        response = self.get_response(request)
        return self._encrypt(response, record)

    def _encrypt(self, response, record):
        content_type = response.get("Content-Type", "")
        eligible = (
            not getattr(response, "streaming", False)
            and response.status_code not in (204, 304)
            and "json" in content_type.split(";")[0]
            and not response.has_header("Content-Encoding")
            and bool(response.content)
        )
        response["Vary"] = ", ".join(part for part in [response.get("Vary"), REQUEST_HEADER, KEY_ID_HEADER] if part)
        if not eligible:
            # files, streams and empty responses are sent as they are, and say so
            response[RESULT_HEADER] = "false"
            return response

        key = base64.b64decode(record.key)
        envelope = encrypt_payload(key, record.key_id, response.status_code, response.content, content_type)
        encrypted = HttpResponse(
            json.dumps(envelope), status=response.status_code, content_type=f"{CONTENT_TYPE}; charset=utf-8"
        )
        for header, header_value in response.items():
            if header.lower() not in SKIPPED_HEADERS:
                encrypted[header] = header_value
        for cookie in response.cookies.values():
            encrypted.cookies[cookie.key] = cookie
        encrypted[RESULT_HEADER] = "true"
        encrypted["Cache-Control"] = "no-store"
        type(record).objects.filter(pk=record.pk).update(last_used_at=timezone.now())
        return encrypted
