#!/usr/bin/env python3
"""
Compare (default) or write (--write) Eaglelion's .env files from Vault, where they are kept as the source of truth.
The apps don't need these files: they start with their settings straight from Vault (vault-run.py). Writing them is
only for exporting to another machine or for running something by hand without Vault.

  python3 infrastructure/vault/scripts/env-from-vault.py            # which files differ from Vault (names only)
  python3 infrastructure/vault/scripts/env-from-vault.py --write    # write the .env files from Vault (mode 600)

  python3 infrastructure/vault/scripts/env-from-vault.py --write --out DIR   # write them under DIR instead

Written files keep a copy of the previous one as .env.before-vault. Never prints values.
"""

import os
import shutil
import sys
from pathlib import Path

from vaultlib import ENV_FILES, KV_MOUNT, REPO, VaultError, admin_login, fail, format_env, kv_path, parse_env, request
from vaultlib import write_private

args = sys.argv[1:]
write = "--write" in args
out = Path(args[args.index("--out") + 1]).resolve() if "--out" in args and args.index("--out") + 1 < len(args) else None
if "--out" in args and not out:
    fail("--out needs a folder")
try:
    token = admin_login()
    differing = 0
    for name, relative in ENV_FILES.items():
        try:
            values = request("GET", f"{KV_MOUNT}/data/{kv_path(name)}", token=token)["data"]["data"]
        except VaultError:
            print(f"- {relative}: not in Vault, skipped")
            continue
        path = (out or REPO) / relative
        local = parse_env(path.read_text()) if path.exists() else {}
        if local == values:
            print(f"✓ {relative}: same as Vault ({len(values)} settings)")
            continue
        differing += 1
        missing = sorted(set(values) - set(local))
        extra = sorted(set(local) - set(values))
        changed = sorted(key for key in set(values) & set(local) if values[key] != local[key])
        print(f"≠ {relative}: missing {missing or '-'}, only local {extra or '-'}, different values {changed or '-'}")
        if write:
            if path.exists():
                backup = path.with_name(path.name + ".before-vault")
                shutil.copy2(path, backup)
                os.chmod(backup, 0o600)  # it holds secrets too
            write_private(
                path,
                format_env(
                    values,
                    f"Written from Vault: {KV_MOUNT}/{kv_path(name)}\nEdit it in Vault, then run env-from-vault.py --write",
                ),
            )
            print(f"  written from Vault (previous copy: {path.name}.before-vault)")
    if differing and not write:
        print("\nRun with --write to replace them with what Vault holds.")
except VaultError as error:
    fail(str(error))
