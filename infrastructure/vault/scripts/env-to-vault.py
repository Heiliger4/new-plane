#!/usr/bin/env python3
"""
Store Eaglelion's .env files in Vault, one secret per file (secret/eaglelion/<environment>/<name>, environment
"local" unless EAGLELION_ENV says otherwise), then read each back and check every value matches. Vault keeps every
earlier version, so a mistake can be rolled back from the UI. Prints names and counts, never values.
"""

from vaultlib import ENV_FILES, KV_MOUNT, REPO, VaultError, admin_login, fail, kv_path, parse_env, request

try:
    token = admin_login()
    stored = 0
    for name, relative in ENV_FILES.items():
        path = REPO / relative
        if not path.exists():
            print(f"- {relative}: not found, skipped")
            continue
        values = parse_env(path.read_text())
        result = request("POST", f"{KV_MOUNT}/data/{kv_path(name)}", {"data": values}, token=token)
        back = request("GET", f"{KV_MOUNT}/data/{kv_path(name)}", token=token)["data"]["data"]
        if back != values:
            fail(f"{name}: what Vault returned doesn't match {relative}")
        version = result.get("data", {}).get("version")
        print(f"✓ {relative} -> {KV_MOUNT}/{kv_path(name)}: {len(values)} settings (version {version}, verified)")
        stored += 1
    print(f"\n{stored} files stored in Vault.")
except VaultError as error:
    fail(str(error))
