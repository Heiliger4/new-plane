#!/usr/bin/env python3
"""Fill this project's Vault from another Vault's settings: every secret/eaglelion/<env>/<name> there is read (never
changed) and written to the same path here, with its localhost ports moved (--port-map).

    python3 infrastructure/vault/scripts/copy-env.py --from-addr http://127.0.0.1:8200 \
        --from-login infrastructure/vault/.secrets/shared-vault-8200/admin.json \
        --port-map 3000:13000 --port-map 3001:13001 --port-map 3002:13002 --port-map 3100:13100 \
        --port-map 8000:18000 --port-map 5433:15433 --port-map 6379:16379 --port-map 5672:25672 \
        --port-map 9000:19000 --blank TELEGRAM_BOT_TOKEN

A port is moved in localhost / 127.0.0.1 addresses, and in PORT / *_PORT settings except in --keep-ports components
(docker-stack: its ports are the ones inside the containers). --blank empties a setting (e.g. a bot token that must
not run in two copies at once). An entry that already exists here is left alone unless --force. Prints names only,
never a value. The destination is this project's Vault (VAULT_ADDR, the admin login in .secrets/admin.json).
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vaultlib  # noqa: E402
from vaultlib import ENVIRONMENT, KV_MOUNT, VaultError, admin_login, fail, request  # noqa: E402

ADDRESS = re.compile(r"((?:localhost|127\.0\.0\.1):)(\d+)\b")


def entries(token, addr=None):
    """The names under secret/eaglelion/<env> (api, web, jenkins...); none when there are none yet."""
    try:
        listed = call("LIST", f"{KV_MOUNT}/metadata/eaglelion/{ENVIRONMENT}", token, addr, ok=(200,))
    except VaultError as error:
        if "(404)" in str(error):
            return []
        raise
    return [key for key in listed["data"]["keys"] if not key.endswith("/")]


def call(method, path, token, addr=None, **kwargs):
    """A Vault request, to the source Vault when addr is given (vaultlib talks to VAULT_ADDR)."""
    own = vaultlib.VAULT_ADDR
    vaultlib.VAULT_ADDR = (addr or own).rstrip("/")
    try:
        return request(method, path, token=token, **kwargs)
    finally:
        vaultlib.VAULT_ADDR = own


def moved(key, value, ports, bare_ports):
    value = str(value)
    if bare_ports and (key == "PORT" or key.endswith("_PORT")):
        return ports.get(value, value)
    return ADDRESS.sub(lambda match: match.group(1) + ports.get(match.group(2), match.group(2)), value)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--from-addr", required=True, help="the Vault to read, e.g. http://127.0.0.1:8200")
    parser.add_argument("--from-login", required=True, help="that Vault's admin login file (username, password)")
    parser.add_argument("--port-map", action="append", default=[], metavar="OLD:NEW")
    parser.add_argument("--keep-ports", action="append", default=["docker-stack"], metavar="NAME")
    parser.add_argument("--blank", action="append", default=[], metavar="KEY")
    parser.add_argument("--skip", action="append", default=["seed-accounts"], metavar="NAME")
    parser.add_argument("--force", action="store_true", help="replace entries that already exist here")
    args = parser.parse_args()
    if args.from_addr.rstrip("/") == vaultlib.VAULT_ADDR:
        fail(f"--from-addr is this project's own Vault ({vaultlib.VAULT_ADDR})")
    try:
        ports = dict(pair.split(":", 1) for pair in args.port_map)
    except ValueError:
        fail("--port-map takes OLD:NEW, e.g. 5433:15433")

    try:
        login = json.loads(Path(args.from_login).read_text())
        source = call(
            "POST",
            f"auth/userpass/login/{login['username']}",
            None,
            args.from_addr,
            body={"password": login["password"]},
        )["auth"]["client_token"]
        token = admin_login()
        existing = set(entries(token))
        names = [name for name in entries(source, args.from_addr) if name not in args.skip]
        if not names:
            fail(f"nothing at {KV_MOUNT}/eaglelion/{ENVIRONMENT} in {args.from_addr}")
        for name in names:
            if name in existing and not args.force:
                print(f"- {name}: already here, left alone (--force replaces it)")
                continue
            path = f"{KV_MOUNT}/data/eaglelion/{ENVIRONMENT}/{name}"
            values = call("GET", path, source, args.from_addr)["data"]["data"]
            bare_ports = name not in args.keep_ports
            copied = {
                key: "" if key in args.blank else moved(key, value, ports, bare_ports) for key, value in values.items()
            }
            request("POST", path, {"data": copied}, token=token)
            if request("GET", path, token=token)["data"]["data"] != copied:
                fail(f"{name}: the copy doesn't read back the same")
            changed = sorted(key for key in values if str(values[key]) != copied[key])
            print(f"✓ {name}: {len(copied)} settings copied; changed: {', '.join(changed) or 'none'}")
        call("POST", "auth/token/revoke-self", source, args.from_addr)
    except (VaultError, OSError, KeyError, ValueError) as error:
        fail(str(error))


if __name__ == "__main__":
    main()
