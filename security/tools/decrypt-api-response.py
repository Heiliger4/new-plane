#!/usr/bin/env python3
"""
Decrypt an encrypted API response (X-Encrypt-Response: true).

    curl -s -H "X-Api-Key: $KEY" -H "X-Encrypt-Response: true" https://host/api/v1/users/me/ \
      | python security/tools/decrypt-api-response.py --key "$RESPONSE_KEY"

The key is the base64 value returned once by POST /api/users/me/response-encryption-keys/. Pass it with --key or
the RESPONSE_ENCRYPTION_KEY environment variable (avoid putting it in your shell history). Exits with status 1 and
prints nothing but an error if the response was tampered with or the key is wrong.
Requires: pip install cryptography
"""

import argparse
import base64
import json
import os
import sys

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def decrypt(envelope, key_b64):
    if not envelope.get("encrypted") or envelope.get("alg") != "AES-256-GCM" or envelope.get("version") != 1:
        raise ValueError("not an encrypted response envelope (version 1, AES-256-GCM)")
    key = base64.b64decode(key_b64)
    nonce = base64.b64decode(envelope["nonce"])
    sealed = base64.b64decode(envelope["ciphertext"]) + base64.b64decode(envelope["tag"])
    return AESGCM(key).decrypt(nonce, sealed, envelope["aad"].encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", default=os.environ.get("RESPONSE_ENCRYPTION_KEY"), help="base64 response key")
    parser.add_argument("file", nargs="?", help="response body file (default: stdin)")
    args = parser.parse_args()
    if not args.key:
        parser.error("give the key with --key or RESPONSE_ENCRYPTION_KEY")
    raw = open(args.file).read() if args.file else sys.stdin.read()
    try:
        plaintext = decrypt(json.loads(raw), args.key)
    except InvalidTag:
        sys.exit("decryption failed: the response was modified or the key is wrong")
    except (ValueError, KeyError) as error:
        sys.exit(f"decryption failed: {error}")
    try:
        print(json.dumps(json.loads(plaintext), indent=2))
    except ValueError:
        sys.stdout.write(plaintext.decode())


if __name__ == "__main__":
    main()
