#!/usr/bin/env python3
"""
Start a program with its settings read from Vault, so no .env file has to be on disk.

  vault-run.py api -- .venv/bin/python manage.py runserver        # the API's settings as environment variables
  vault-run.py web,admin -- pnpm --filter=web --filter=admin dev   # several components (later ones win)
  vault-run.py --files docker-stack,api -- docker compose -f infrastructure/docker/compose/local.yml up -d

Settings are read with the read-only eaglelion-app login (.secrets/app.json); its token is revoked straight after.
They are handed to the program as environment variables only, never written to the project or printed.

--files is for Docker Compose, whose env_file entries need a file: each component is written to a private
temporary file (in /run/user/<you>, which is in memory, readable by you only), its path is passed as
EAGLELION_<COMPONENT>_ENV_FILE (e.g. EAGLELION_API_ENV_FILE, which the compose files use), and the files are deleted
as soon as the command ends. The docker-stack settings are also passed as environment variables, since Compose fills
the ${...} placeholders in the compose files from them.

Only before Vault is set up (no .secrets/init.json or app.json, e.g. a fresh clone) are the .env files used; once it
is, settings come from Vault only and nothing falls back to a file.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from vaultlib import (
    APP_FILE,
    ENV_FILES,
    INIT_FILE,
    VAULT_ONLY,
    REPO,
    VaultError,
    app_login,
    fail,
    format_env,
    parse_env,
    read_settings,
)
from vaultlib import request, write_private

USAGE = "usage: vault-run.py [--files] COMPONENT[,COMPONENT...] -- COMMAND [ARGS...]"


def file_variable(name):
    return "EAGLELION_" + name.upper().replace("-", "_") + "_ENV_FILE"


def load(names):
    """Each component's settings: from Vault once it's set up, otherwise from its .env file."""
    if INIT_FILE.exists() and not APP_FILE.exists():
        # Vault is in use: never fall back to .env files
        fail(f"Vault is set up but {APP_FILE} is missing: run infrastructure/vault/scripts/setup.py")
    if not APP_FILE.exists():
        vault_only = [name for name in names if name in VAULT_ONLY]
        if vault_only:
            fail(f"{', '.join(vault_only)}: kept in Vault only, and Vault isn't set up (see infrastructure/vault)")
        settings = {}
        for name in names:
            path = REPO / ENV_FILES[name]
            if not path.exists():
                fail(f"{ENV_FILES[name]} is missing and Vault isn't set up (infrastructure/vault/README.md)")
            settings[name] = parse_env(path.read_text())
        return settings
    token = app_login()
    try:
        return {name: read_settings(name, token) for name in names}
    finally:
        request("POST", "auth/token/revoke-self", token=token)


def main(argv):
    as_files = "--files" in argv[:2]
    if as_files:
        argv = [arg for arg in argv if arg != "--files"]
    if len(argv) < 3 or argv[1] != "--":
        fail(USAGE)
    names = argv[0].split(",")
    unknown = [name for name in names if name not in ENV_FILES and name not in VAULT_ONLY]
    if unknown:
        fail(f"unknown component {unknown}; known: {', '.join([*ENV_FILES, *sorted(VAULT_ONLY)])}")
    command = argv[2:]
    try:
        settings = load(names)
    except VaultError as error:
        fail(
            f"couldn't read the settings from Vault: {error} (is it unsealed? python3 infrastructure/vault/scripts/start.py)"
        )

    env = os.environ.copy()
    if not as_files:
        for name in names:
            env.update({key: str(value) for key, value in settings[name].items()})
        # Starting the given command with its settings is what this script is for; it is run by the developer
        # nosemgrep: python.lang.security.audit.dangerous-os-exec-tainted-env-args.dangerous-os-exec-tainted-env-args
        os.execvpe(command[0], command, env)

    runtime = os.environ.get("XDG_RUNTIME_DIR")
    folder = Path(
        tempfile.mkdtemp(prefix="eaglelion-vault-", dir=runtime if runtime and os.path.isdir(runtime) else None)
    )
    try:
        for name in names:
            path = folder / f"{name}.env"
            write_private(path, format_env(settings[name], "Temporary copy from Vault; deleted when the command ends"))
            env[file_variable(name)] = str(path)
        # Compose also fills ${...} in the compose files from the .env next to them (docker-stack): hand it those
        # values directly, the way it reads them when that file is there
        if "docker-stack" in names:
            env.update({key: str(value) for key, value in settings["docker-stack"].items()})
        return subprocess.run(command, env=env).returncode
    except KeyboardInterrupt:
        return 130
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
