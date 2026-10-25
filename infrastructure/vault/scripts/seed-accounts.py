#!/usr/bin/env python3
"""
Give each demo account of the seed_demo_workspaces command its own temporary password, kept in Vault only
(secret/eaglelion/<environment>/seed-accounts, one setting per account, e.g. SEED_PASSWORD_ABEL_MEKONNEN).

  python3 infrastructure/vault/scripts/seed-accounts.py SEED_PASSWORD_ABEL_MEKONNEN SEED_PASSWORD_...

Settings that already have a password are left alone, so running it again changes nothing; only missing ones are
generated (random, unique, meeting the app's password policy) and stored as a new version of the secret. The seed
then starts with them through vault-run.py (component seed-accounts). Prints names and counts, never values.
People are asked to change the password at their first sign-in; read a temporary one in the Vault UI.
"""

import re
import secrets
import string
import sys

from vaultlib import KV_MOUNT, VaultError, admin_login, fail, kv_path, request

NAME = re.compile(r"^SEED_PASSWORD_[A-Z0-9_]+$")
LENGTH = 20
# the app's policy wants upper and lower case letters, a number and a special character
CLASSES = (string.ascii_uppercase, string.ascii_lowercase, string.digits, "!@#$%^&*-_=+")


def new_password():
    alphabet = "".join(CLASSES)
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(LENGTH))
        if all(any(character in group for character in password) for group in CLASSES):
            return password


def main(names):
    if not names:
        fail(__doc__.strip().splitlines()[3].strip())
    invalid = [name for name in names if not NAME.match(name)]
    if invalid:
        fail(f"not a seed account setting: {', '.join(invalid)}")
    path = f"{KV_MOUNT}/data/{kv_path('seed-accounts')}"
    token = admin_login()
    try:
        current = request("GET", path, token=token)["data"]["data"]
    except VaultError as error:
        if "(404)" not in str(error):
            raise
        current = {}
    missing = [name for name in dict.fromkeys(names) if not current.get(name)]
    if not missing:
        print(f"✓ all {len(set(names))} demo accounts already have a password in Vault")
        return
    values = {**current, **{name: new_password() for name in missing}}
    version = request("POST", path, {"data": values}, token=token).get("data", {}).get("version")
    back = request("GET", path, token=token)["data"]["data"]
    if any(back.get(name) != values[name] for name in missing):
        fail("what Vault returned doesn't match what was stored")
    where = f"{KV_MOUNT}/{kv_path('seed-accounts')}"
    print(f"✓ {len(missing)} new demo account passwords stored in Vault ({where}, version {version})")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except VaultError as error:
        fail(str(error))
