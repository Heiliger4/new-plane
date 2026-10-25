#!/usr/bin/env python3
"""Start Eaglelion's Vault and unseal it (it starts sealed after every restart)."""

import subprocess
import sys

from vaultlib import INIT_FILE, VAULT_ADDR, VAULT_DIR, VaultError, fail, unseal, wait_until_up

try:
    subprocess.run(["docker", "compose", "-f", str(VAULT_DIR / "compose.yml"), "up", "-d"], check=True)
    state = wait_until_up()
    if not state.get("initialized"):
        print("Vault is running but not set up yet: python3 infrastructure/vault/scripts/setup.py")
        sys.exit(0)
    if not INIT_FILE.exists():
        print("Vault is sealed; unseal it with 3 of its keys (vault operator unseal), or put them in", INIT_FILE)
        sys.exit(0)
    unseal()
    print(f"✓ Vault is running and unsealed: {VAULT_ADDR}/ui")
except (VaultError, subprocess.CalledProcessError) as error:
    fail(str(error))
