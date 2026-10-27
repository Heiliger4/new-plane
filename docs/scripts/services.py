#!/usr/bin/env python3
"""Every service of both copies of the app on this PC, numbered, with its login and whether it is up right now:
eagleup (/home/zero/Documents/eagleup) and plane-custom (/home/zero/Videos/plane-custom); the same script is in both.

    ./docs/scripts/services.sh [both|eagleup|plane-custom] [--no-secrets]     (or: ./docs/scripts/run.sh services)

Each copy's logins come from its own Vault, read-only (eagleup's on 18200, plane-custom's on 8200), with the login in
that copy's infrastructure/vault/.secrets/admin.json. --no-secrets masks the passwords. Nothing is written anywhere:
only port checks, the process list, `docker ps` and Vault reads. Standard library only.
"""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "infrastructure/vault/scripts"))
import vaultlib  # noqa: E402

# the same script lives in both copies, so each copy is named by its own folder
EAGLEUP = Path("/home/zero/Documents/eagleup")
PLANE_CUSTOM = Path("/home/zero/Videos/plane-custom")
COPIES = {
    "eagleup": {
        "title": "EAGLEUP",
        "folder": str(EAGLEUP),
        "accent": "\033[38;5;39m",  # blue
        "vault": "http://127.0.0.1:18200",
        "vault_login": EAGLEUP / "infrastructure/vault/.secrets/admin.json",
        "prefixes": ("eagleup-",),
        "ports": {
            "web": 13000,
            "admin": 13001,
            "space": 13002,
            "live": 13100,
            "api": 18000,
            "vault": 18200,
            "jenkins": 18080,
            "minio": 19090,
            "s3": 19000,
            "mq": 25673,
            "amqp": 25672,
            "pgadmin": 15050,
            "postgres": 15433,
            "redisinsight": 15540,
            "redis": 16379,
        },
    },
    "plane-custom": {
        "title": "PLANE-CUSTOM",
        "folder": str(PLANE_CUSTOM),
        "accent": "\033[38;5;208m",  # orange
        "vault": "http://127.0.0.1:8200",
        "vault_login": PLANE_CUSTOM / "infrastructure/vault/.secrets/admin.json",
        "prefixes": ("plane-custom-", "eaglelion-"),  # its Vault and Jenkins kept the old eaglelion-* names
        "ports": {
            "web": 3000,
            "admin": 3001,
            "space": 3002,
            "live": 3100,
            "api": 8000,
            "vault": 8200,
            "jenkins": 8080,
            "minio": 9090,
            "s3": 9000,
            "mq": 15672,
            "amqp": 5672,
            "pgadmin": 5050,
            "postgres": 5433,
            "redisinsight": 5540,
            "redis": 6379,
        },
    },
}

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(code, text):
    return f"{code}{text}\033[0m" if COLOR else text


BOLD, DIM, GREEN, RED, GREY, CYAN, YELLOW = (
    "\033[1m",
    "\033[2m",
    "\033[32m",
    "\033[31m",
    "\033[90m",
    "\033[36m",
    "\033[33m",
)
# columns: #, service, address, runs in, status (the box is ~118 wide)
WIDTHS = (3, 21, 37, 33, 8)


def port_open(port):
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def process_running(pattern, folder):
    """A process matching pattern whose working folder is inside folder (each copy runs its own)."""
    for pid in subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True).stdout.split():
        try:
            if os.readlink(f"/proc/{pid}/cwd").startswith(folder):
                return True
        except OSError:
            continue
    return False


def published_ports():
    """{host port: container name} for every running container."""
    found = {}
    try:
        out = subprocess.run(["docker", "ps", "--format", "{{.Names}}\t{{.Ports}}"], capture_output=True, text=True)
    except OSError:
        return found
    for line in out.stdout.splitlines():
        name, _, ports = line.partition("\t")
        for mapping in ports.split(", "):
            if "->" in mapping:
                found[int(mapping.split("->")[0].rsplit(":", 1)[1].split("-")[0])] = name
    return found


def all_containers():
    """The names of every running container (also those without a published port)."""
    try:
        out = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True)
    except OSError:
        return []
    return out.stdout.split()


def settings(copy):
    """docker-stack, api and jenkins settings and the Vault admin login, from this copy's own Vault (read-only)."""
    try:
        login = json.loads(Path(copy["vault_login"]).read_text())
        vaultlib.VAULT_ADDR = copy["vault"]
        token = vaultlib.request("POST", f"auth/userpass/login/{login['username']}", {"password": login["password"]})
        token = token["auth"]["client_token"]
        values = {}
        for name in ("api", "docker-stack", "jenkins"):
            try:
                values.update(vaultlib.read_settings(name, token))
            except vaultlib.VaultError:
                pass
        vaultlib.request("POST", "auth/token/revoke-self", token=token)
        return {**values, "VAULT_USER": login["username"], "VAULT_PASSWORD": login["password"]}
    except (vaultlib.VaultError, OSError, KeyError, ValueError) as error:
        return {"_error": str(error)}


def rows(copy, s, mask):
    p = copy["ports"]

    def get(key):
        return s.get(key) or "?"

    def secret(key):
        return "••••••••" if mask and s.get(key) else get(key)

    def userpass(user_key, password_key):
        return f"user {get(user_key)} · password {secret(password_key)}"

    app = "your own account (made in the app)"
    telegram = bool(s.get("TELEGRAM_BOT_TOKEN"))
    return [
        ("Apps", "Web app", f"http://localhost:{p['web']}", p["web"], app),
        ("Apps", "Super Admin", f"http://localhost:{p['admin']}/super-admin/", p["admin"], "the instance admin"),
        (
            "Apps",
            "Space (public pages)",
            f"http://localhost:{p['space']}/spaces/",
            p["space"],
            "none: published boards",
        ),
        ("Apps", "Live (pages editor)", f"http://localhost:{p['live']}/live/health", p["live"], "none"),
        ("Apps", "API", f"http://localhost:{p['api']}/api/instances/", p["api"], app + ", or an API token"),
        ("Jobs", "Worker (Celery)", "background jobs", "celery -A plane worker", "none"),
        ("Jobs", "Beat worker (Celery)", "the schedule", "celery -A plane beat", "none"),
        (
            "Jobs",
            "Telegram bot",
            "polls Telegram" if telegram else "no bot token: off",
            "manage.py telegram_bot" if telegram else None,
            "none",
        ),
        (
            "Data",
            "Postgres",
            f"localhost:{p['postgres']}",
            p["postgres"],
            f"database {get('POSTGRES_DB')} · " + userpass("POSTGRES_USER", "POSTGRES_PASSWORD"),
        ),
        (
            "Data",
            "Redis (Valkey)",
            f"localhost:{p['redis']}",
            p["redis"],
            f"password {secret('REDIS_PASSWORD')} (no user)",
        ),
        (
            "Data",
            "RabbitMQ (AMQP)",
            f"localhost:{p['amqp']}",
            p["amqp"],
            userpass("RABBITMQ_USER", "RABBITMQ_PASSWORD"),
        ),
        (
            "Data",
            "RabbitMQ management",
            f"http://localhost:{p['mq']}",
            p["mq"],
            userpass("RABBITMQ_USER", "RABBITMQ_PASSWORD"),
        ),
        ("Data", "MinIO (S3 API)", f"http://localhost:{p['s3']}", p["s3"], f"bucket {get('AWS_S3_BUCKET_NAME')}"),
        (
            "Data",
            "MinIO console",
            f"http://localhost:{p['minio']}",
            p["minio"],
            userpass("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"),
        ),
        (
            "Tools",
            "pgAdmin",
            f"http://localhost:{p['pgadmin']}",
            p["pgadmin"],
            f"email {get('PGADMIN_DEFAULT_EMAIL')} · password {secret('PGADMIN_DEFAULT_PASSWORD')} · server: plane-db:5432",
        ),
        (
            "Tools",
            "RedisInsight",
            f"http://localhost:{p['redisinsight']}",
            p["redisinsight"],
            f"no login · add the database plane-redis:6379, password {secret('REDIS_PASSWORD')}",
        ),
        (
            "Tools",
            "Vault",
            f"http://127.0.0.1:{p['vault']}/ui",
            p["vault"],
            "method Username · " + userpass("VAULT_USER", "VAULT_PASSWORD"),
        ),
        (
            "Tools",
            "Jenkins (CI)",
            f"http://127.0.0.1:{p['jenkins']}",
            p["jenkins"],
            userpass("JENKINS_ADMIN_USER", "JENKINS_ADMIN_PASSWORD"),
        ),
    ]


def border(left, middle, right):
    return paint(DIM, "  " + left + middle.join("─" * (width + 2) for width in WIDTHS) + right)


def cells(values, colors):
    bar = paint(DIM, "│")
    parts = [
        paint(color, f" {value:<{width}} ") if color else f" {value:<{width}} "
        for value, width, color in zip(values, WIDTHS, colors)
    ]
    return "  " + bar + bar.join(parts) + bar


def show(key, copy, mask, containers):
    s = settings(copy)
    accent = copy["accent"]
    total = sum(WIDTHS) + 3 * len(WIDTHS) + 1
    print()
    print(paint(accent + BOLD, "  ╔" + "═" * (total - 2) + "╗"))
    title = f"  {copy['title']}  ·  {copy['folder']}"
    print(paint(accent + BOLD, "  ║") + paint(accent + BOLD, f"{title:<{total - 2}}") + paint(accent + BOLD, "║"))
    print(paint(accent + BOLD, "  ╚" + "═" * (total - 2) + "╝"))
    if "_error" in s:
        print(paint(YELLOW, f"    logins unavailable ({s['_error']}); is its Vault running?"))
        s = {}
    print(border("┌", "┬", "┐"))
    print(cells(("#", "SERVICE", "ADDRESS", "RUNS IN", "STATUS"), (BOLD,) * 5))
    group, up, off, mine = None, 0, 0, set()
    listed = rows(copy, s, mask)
    for number, (kind, name, address, check, login) in enumerate(listed, 1):
        if kind != group:
            group = kind
            print(border("├", "┼", "┤"))
        if check is None:
            state, runs_in = "off", "host process"
        elif isinstance(check, str):
            state, runs_in = ("up" if process_running(check, copy["folder"]) else "down"), "host process"
        else:
            container = containers.get(check)
            state = "up" if port_open(check) else "down"
            runs_in = container if container else "host process"
            if container:
                mine.add(container)
        up += state == "up"
        off += state == "off"
        dot = {"up": paint(GREEN, "● up    "), "down": paint(RED, "● down  "), "off": paint(GREY, "○ off   ")}[state]
        bar = paint(DIM, "│")
        line = cells((f"{number:>2}", name, address, runs_in), (BOLD, None, CYAN, DIM))
        print(f"{line} {dot} {bar}")
        print(paint(DIM, "  │     │") + paint(YELLOW, f"   ↳ {login}"))
    print(border("└", "┴", "┘"))
    running = sorted(c for c in all_containers() if c.startswith(copy["prefixes"]))
    print(
        paint(
            accent + BOLD,
            f"    {key}: {len(listed)} services, {up} up"
            + (f", {off} off" if off else "")
            + f" · {len(running)} containers running",
        )
    )
    return key, len(listed), up, len(running)


def main():
    args = sys.argv[1:]
    mask = "--no-secrets" in args
    which = next((a for a in args if not a.startswith("--")), "both")
    if which not in ("both", *COPIES):
        sys.exit("usage: services.sh [both|eagleup|plane-custom] [--no-secrets]")
    containers = published_ports()
    total_width = sum(WIDTHS) + 3 * len(WIDTHS) + 3
    line = "━" * total_width
    print()
    print(paint(BOLD + CYAN, line))
    print(paint(BOLD + CYAN, "  🦅  EAGLELION · every service on this PC") + paint(DIM, "   (all on 127.0.0.1 only)"))
    print(paint(BOLD + CYAN, line))
    totals = [show(key, copy, mask, containers) for key, copy in COPIES.items() if which in ("both", key)]
    every = subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True).stdout.split()
    print()
    print(paint(BOLD + CYAN, line))
    print(
        "  "
        + "   ·   ".join(f"{key}: {up}/{count} up, {boxes} containers" for key, count, up, boxes in totals)
        + f"   ·   {len(every)} containers running on this PC"
    )
    print(paint(DIM, "  passwords are shown only here (never paste them): --no-secrets hides them"))
    print(
        paint(
            DIM,
            "  eagleup: ./docs/scripts/run.sh · stop.sh here      plane-custom: its own run.sh · stop.sh in its folder",
        )
    )
    print(paint(BOLD + CYAN, line))
    print()


if __name__ == "__main__":
    main()
