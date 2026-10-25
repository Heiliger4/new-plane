"""
Shared helpers for Eaglelion's Vault scripts: talking to the Vault API, the local secrets folder, signing in as the
admin, and reading and writing .env files. Standard library only. Never prints a secret value.
"""

import getpass
import json
import os
import re
import stat
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

VAULT_ADDR = os.environ.get("VAULT_ADDR", "http://127.0.0.1:8200").rstrip("/")
VAULT_DIR = Path(__file__).resolve().parents[1]
REPO = VAULT_DIR.parents[1]
# unseal keys and the admin login live here: git-ignored, readable by you only
SECRETS_DIR = VAULT_DIR / ".secrets"
INIT_FILE = SECRETS_DIR / "init.json"
ADMIN_FILE = SECRETS_DIR / "admin.json"
# the read-only login the apps start with (policy eaglelion-read: can read secret/eaglelion/*, nothing else)
APP_FILE = SECRETS_DIR / "app.json"
APP_USER = "eaglelion-app"

KV_MOUNT = "secret"
ENVIRONMENT = os.environ.get("EAGLELION_ENV", "local")
# each .env file and where it is kept in Vault (secret/eaglelion/<environment>/<name>)
ENV_FILES = {
    "docker-stack": "infrastructure/docker/compose/.env",
    "api": "apps/api/.env",
    "web": "apps/web/.env",
    "admin": "apps/admin/.env",
    "space": "apps/space/.env",
    "live": "apps/live/.env",
}
# settings kept in Vault only, never in a file (same place: secret/eaglelion/<environment>/<name>)
VAULT_ONLY = {
    # the demo accounts' temporary passwords for seed_demo_workspaces (scripts/seed-accounts.py fills it)
    "seed-accounts",
}


class VaultError(Exception):
    pass


def request(method, path, body=None, token=None, ok=(200, 204)):
    """Call the Vault API. The token goes in X-Vault-Token (how Vault authenticates every request)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{VAULT_ADDR}/v1/{path.lstrip('/')}", data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Vault-Token", token)
    try:
        # The Vault address is set by whoever runs the script (VAULT_ADDR), never by a request
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(req, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except urllib.error.URLError as error:
        raise VaultError(f"Vault isn't reachable at {VAULT_ADDR}: {error.reason}") from None
    except OSError as error:  # e.g. the connection reset while Vault is still starting
        raise VaultError(f"Vault isn't reachable at {VAULT_ADDR}: {error}") from None
    if status not in ok:
        detail = ""
        try:
            detail = "; ".join(json.loads(raw).get("errors", []))
        except (ValueError, AttributeError):
            pass
        raise VaultError(f"{method} {path} failed ({status}) {detail}".strip())
    return json.loads(raw) if raw else {}


def health():
    """Vault's state: {'initialized': bool, 'sealed': bool}."""
    return request("GET", "sys/health", ok=(200, 429, 472, 473, 501, 503))


def wait_until_up(seconds=60):
    deadline = time.time() + seconds
    while True:
        try:
            return health()
        except VaultError:
            if time.time() > deadline:
                raise
            time.sleep(1)


def write_private(path, content):
    """Write a file only its owner can read (folder 700, file 600)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # 0o700: the owner only, which is the point
    # nosemgrep: python.lang.security.audit.insecure-file-permissions.insecure-file-permissions
    os.chmod(path.parent, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(content)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def read_json(path):
    return json.loads(path.read_text()) if path.exists() else None


def wait_until_active(seconds=60):
    """After unsealing, Vault's storage elects this node leader before it serves requests: wait for that."""
    deadline = time.time() + seconds
    while True:
        state = health()
        if not state.get("sealed") and not state.get("standby"):
            return state
        if time.time() > deadline:
            raise VaultError("Vault was unsealed but didn't become active")
        time.sleep(1)


def unseal():
    """Unseal Vault with the keys saved at initialisation, and wait until it serves requests."""
    state = health()
    if not state.get("initialized"):
        raise VaultError("Vault isn't initialised yet: run infrastructure/vault/scripts/setup.py")
    if state.get("sealed"):
        init = read_json(INIT_FILE)
        if not init:
            raise VaultError(f"Vault is sealed and there are no unseal keys in {INIT_FILE}")
        for key in init["unseal_keys_b64"][: init["threshold"]]:
            if not request("PUT", "sys/unseal", {"key": key}).get("sealed"):
                break
        else:
            raise VaultError("Vault is still sealed after using the saved keys")
    wait_until_active()
    return True


def admin_login():
    """A token for the admin user: from VAULT_TOKEN, the saved admin login, or a password prompt."""
    if os.environ.get("VAULT_TOKEN"):
        return os.environ["VAULT_TOKEN"]
    saved = read_json(ADMIN_FILE)
    username = saved["username"] if saved else input("Vault username: ")
    password = saved["password"] if saved else getpass.getpass("Vault password: ")
    result = request("POST", f"auth/userpass/login/{username}", {"password": password})
    return result["auth"]["client_token"]


def app_login():
    """A short-lived, read-only token for starting the apps (the eaglelion-app login saved by setup.py)."""
    saved = read_json(APP_FILE)
    if not saved:
        raise VaultError(f"no app login in {APP_FILE}: run infrastructure/vault/scripts/setup.py")
    result = request("POST", f"auth/userpass/login/{saved['username']}", {"password": saved["password"]})
    return result["auth"]["client_token"]


def read_settings(name, token):
    """One component's settings (e.g. "api") from Vault."""
    return request("GET", f"{KV_MOUNT}/data/{kv_path(name)}", token=token)["data"]["data"]


# --- .env files -------------------------------------------------------------------------------------------------

LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def parse_env(text):
    """KEY=value lines as a dict (later lines win), the way the shell and dotenv read them: quotes removed,
    "# comments" after unquoted values dropped."""
    values = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = LINE.match(line)
        if not match:
            continue
        key, raw = match.groups()
        if raw[:1] in ("'", '"') and raw.rfind(raw[0]) > 0:
            quote = raw[0]
            inner = raw[1 : raw.rfind(quote)]
            value = inner.replace('\\"', '"').replace("\\\\", "\\") if quote == '"' else inner
        else:
            value = re.split(r"\s+#", raw, maxsplit=1)[0].strip()
        values[key] = value
    return values


def format_env(values, header):
    """Values as a .env file both the shell (set -a; source) and dotenv read the same way."""
    lines = [f"# {line}" if line else "#" for line in header.splitlines()]
    for key in sorted(values):
        value = str(values[key])
        if "'" not in value:
            lines.append(f"{key}='{value}'")
        else:
            # rare: a value with a single quote is double-quoted (only quotes and backslashes are escaped, which both
            # readers undo the same way)
            escaped = value.replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'{key}="{escaped}"')
    return "\n".join(lines) + "\n"


def kv_path(name):
    return f"eaglelion/{ENVIRONMENT}/{name}"


def fail(message):
    print(f"✗ {message}", file=sys.stderr)
    sys.exit(1)
