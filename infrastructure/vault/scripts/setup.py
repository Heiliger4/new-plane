#!/usr/bin/env python3
"""
First-time setup of Eaglelion's Vault (safe to run again):

1. initialise it with 5 unseal keys, 3 of which unseal it, and save them in infrastructure/vault/.secrets/init.json
   (git-ignored, readable by you only) before anything else;
2. unseal it;
3. turn on the key/value secrets store at secret/ (versioned), the username & password sign-in, the audit log, and
   the admin and eaglelion-read policies (infrastructure/vault/policies);
4. create the "admin" login for the web UI with a random password, saved in .secrets/admin.json;
5. create the read-only "eaglelion-app" login the apps start with (scripts/vault-run.py), saved in .secrets/app.json;
6. revoke the root token, as HashiCorp recommends; the unseal keys can make a new one if it's ever needed.
"""

import json
import secrets
import sys

from vaultlib import ADMIN_FILE, APP_FILE, APP_USER, INIT_FILE, VAULT_ADDR, VAULT_DIR, VaultError, fail, read_json
from vaultlib import request
from vaultlib import admin_login, unseal, wait_until_up, write_private

SHARES, THRESHOLD = 5, 3


def configure(token):
    mounts = request("GET", "sys/mounts", token=token)
    if "secret/" not in mounts.get("data", mounts):
        request("POST", "sys/mounts/secret", {"type": "kv", "options": {"version": "2"}}, token=token)
        print("✓ secrets store at secret/ (versioned key/value)")
    auths = request("GET", "sys/auth", token=token)
    if "userpass/" not in auths.get("data", auths):
        request("POST", "sys/auth/userpass", {"type": "userpass"}, token=token)
        print("✓ username & password sign-in")
    audits = request("GET", "sys/audit", token=token)
    if "file/" not in audits.get("data", audits):
        request(
            "PUT", "sys/audit/file", {"type": "file", "options": {"file_path": "/vault/logs/audit.log"}}, token=token
        )
        print("✓ audit log at /vault/logs/audit.log (every request; secret values are hashed)")
    for policy in sorted((VAULT_DIR / "policies").glob("*.hcl")):
        request("PUT", f"sys/policies/acl/{policy.stem}", {"policy": policy.read_text()}, token=token)
        print(f"✓ policy {policy.stem}")


def ensure_app_login(token):
    """The apps' login: read-only (eaglelion-read), tokens last 5 minutes, just long enough to start."""
    if APP_FILE.exists():
        return
    password = secrets.token_urlsafe(24)
    request(
        "POST",
        f"auth/userpass/users/{APP_USER}",
        {"password": password, "token_policies": "eaglelion-read", "token_ttl": "5m", "token_max_ttl": "15m"},
        token=token,
    )
    write_private(APP_FILE, json.dumps({"username": APP_USER, "password": password}, indent=2))
    print(f"✓ read-only app login {APP_USER} created; saved in {APP_FILE}")


def main():
    try:
        state = wait_until_up()
        if not state.get("initialized"):
            if INIT_FILE.exists():
                fail(
                    f"{INIT_FILE} exists but Vault isn't initialised: move that file away first (it's from another Vault)"
                )
            result = request("PUT", "sys/init", {"secret_shares": SHARES, "secret_threshold": THRESHOLD})
            write_private(
                INIT_FILE,
                json.dumps(
                    {
                        "unseal_keys_b64": result["keys_base64"],
                        "threshold": THRESHOLD,
                        "root_token": result["root_token"],
                    },
                    indent=2,
                ),
            )
            print(f"✓ initialised ({SHARES} unseal keys, {THRESHOLD} needed); keys saved in {INIT_FILE}")
        unseal()
        print("✓ unsealed")

        init = read_json(INIT_FILE) or {}
        root_token = init.get("root_token")
        if root_token:
            configure(root_token)
            if not ADMIN_FILE.exists():
                password = secrets.token_urlsafe(24)
                request(
                    "POST",
                    "auth/userpass/users/admin",
                    {"password": password, "token_policies": "admin", "token_ttl": "8h", "token_max_ttl": "24h"},
                    token=root_token,
                )
                write_private(ADMIN_FILE, json.dumps({"username": "admin", "password": password}, indent=2))
                print(f"✓ admin login created; saved in {ADMIN_FILE}")
            ensure_app_login(root_token)
            # check the admin login works before giving up the root token
            admin_login()
            request("POST", "auth/token/revoke-self", token=root_token)
            init.pop("root_token")
            init["root_token_revoked"] = True
            write_private(INIT_FILE, json.dumps(init, indent=2))
            print("✓ root token revoked (make a new one with the unseal keys: vault operator generate-root)")
        else:
            # already set up: refresh the policies (and add the app login if it's missing) as the admin
            token = admin_login()
            configure(token)
            ensure_app_login(token)
        print(f"\nVault is ready: {VAULT_ADDR}/ui  (sign in with Method: Username, details in {ADMIN_FILE})")
    except VaultError as error:
        fail(str(error))


if __name__ == "__main__":
    sys.exit(main())
