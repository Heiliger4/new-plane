#!/usr/bin/env python3
"""
Start Eaglelion's Jenkins (infrastructure/jenkins) and wait until it answers on http://127.0.0.1:18080.

The admin login is kept in Vault (secret/eaglelion/<environment>/jenkins: JENKINS_ADMIN_USER, JENKINS_ADMIN_PASSWORD):
the first start creates it there (user "admin", a random password). It is handed to Jenkins as environment variables
only, never written to a file, and the password is never printed. Vault is
started and unsealed first if it isn't already.
"""

import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

JENKINS_DIR = Path(__file__).resolve().parents[1]
REPO = JENKINS_DIR.parents[1]
sys.path.insert(0, str(REPO / "infrastructure" / "vault" / "scripts"))

from vaultlib import KV_MOUNT, VaultError, admin_login, fail, kv_path, read_settings, request  # noqa: E402

URL = "http://127.0.0.1:18080"


def admin_login_settings(token):
    """Jenkins' admin username and password from Vault. The first start creates them (user "admin", a random
    password); a secret from before the username was kept there gets it added, its other values unchanged."""
    path = f"{KV_MOUNT}/data/{kv_path('jenkins')}"
    try:
        settings = read_settings("jenkins", token)
    except VaultError as error:
        if "(404)" not in str(error):  # only a missing secret means "first start"; anything else is a real error
            raise
        settings = {}
    missing = {}
    if not settings.get("JENKINS_ADMIN_USER"):
        missing["JENKINS_ADMIN_USER"] = "admin"
    if not settings.get("JENKINS_ADMIN_PASSWORD"):
        missing["JENKINS_ADMIN_PASSWORD"] = secrets.token_urlsafe(24)
    if missing:
        settings = {**settings, **missing}
        request("POST", path, {"data": settings}, token)
        print(f"✓ Jenkins admin {' and '.join(sorted(k.split('_')[-1].lower() for k in missing))} stored in Vault: "
              f"{KV_MOUNT}/{kv_path('jenkins')}")
    return settings["JENKINS_ADMIN_USER"], settings["JENKINS_ADMIN_PASSWORD"]


def wait_until_up(seconds=300):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            # A fixed address on this machine (Jenkins listens on 127.0.0.1 only): nothing leaves it, nothing is input
            # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected, python.lang.security.audit.insecure-transport.urllib.insecure-urlopen.insecure-urlopen
            with urllib.request.urlopen(f"{URL}/login", timeout=5) as response:  # noqa: S310  # nosec B310
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(3)
    return False


def main():
    try:
        subprocess.run([sys.executable, str(REPO / "infrastructure/vault/scripts/start.py")], check=True)
        token = admin_login()
        user, password = admin_login_settings(token)
    except (VaultError, subprocess.CalledProcessError) as error:
        fail(f"couldn't get the Jenkins admin login from Vault: {error}")
    env = {**os.environ, "JENKINS_ADMIN_USER": user, "JENKINS_ADMIN_PASSWORD": password}
    compose = ["docker", "compose", "-f", str(JENKINS_DIR / "compose.yml")]
    if subprocess.run([*compose, "up", "-d", "--build"], env=env).returncode != 0:
        fail("Jenkins didn't start (see the output above)")
    print("⏳ Waiting for Jenkins to start (the first start takes a few minutes)...")
    if not wait_until_up():
        fail(f"Jenkins didn't answer on {URL}: docker compose -f {JENKINS_DIR / 'compose.yml'} logs jenkins")
    print(f"\n✓ Jenkins is running: {URL}  (user {user}; the login is in the Vault UI at {KV_MOUNT}/{kv_path('jenkins')})")


if __name__ == "__main__":
    sys.exit(main())
