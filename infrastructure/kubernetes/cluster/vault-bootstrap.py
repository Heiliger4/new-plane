#!/usr/bin/env python3
"""Set up the cluster's Vault (namespace platform): initialise, unseal, and configure it. Safe to run again.

    python3 infrastructure/kubernetes/cluster/vault-bootstrap.py            # everything below, idempotent
    python3 infrastructure/kubernetes/cluster/vault-bootstrap.py --unseal   # after a restart: unseal only

What it does:
  1. initialises Vault (5 unseal keys, 3 needed) the first time and keeps the keys and the root token in
     infrastructure/vault/.secrets/cluster-<context>-init.json (git-ignored, readable by you only). On the VPS, print
     them once, give the keys to 3 different people, and delete the file (vps-migration.md, "Vault").
  2. unseals it.
  3. enables the KV store (secret/), the audit log, and Kubernetes sign-in.
  4. writes the policies and roles: each environment reads only its own secrets.
       eagleup-qa   (namespace qa)       → secret/eagleup/qa/*   + the Docker Hub pull login
       eagleup-prod (namespace prod)     → secret/eagleup/prod/* + the Docker Hub pull login
       platform     (namespace platform) → secret/eagleup/platform/*
       ci           (namespace jenkins)  → secret/eagleup/ci/*
       argocd       (namespace argocd)   → secret/eagleup/ci/git (to read the Git repository)
  5. creates every secret the cluster needs, with fresh random passwords, if it doesn't exist yet. Existing secrets
     are never overwritten. The Docker Hub token is copied from the laptop's Vault (secret/eagleup/ci/dockerhub) or
     asked for.
"""

import argparse
import base64
import getpass
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SECRETS_DIR = REPO / "infrastructure/vault/.secrets"
LOCAL_PORT = 18210


def sh(*args, check=True, capture=True):
    return subprocess.run(args, check=check, capture_output=capture, text=True).stdout.strip()


def kube_context():
    return sh("kubectl", "config", "current-context")


def port_forward():
    proc = subprocess.Popen(
        ["kubectl", "-n", "platform", "port-forward", "svc/vault", f"{LOCAL_PORT}:8200"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        try:
            socket.create_connection(("127.0.0.1", LOCAL_PORT), timeout=1).close()
            return proc
        except OSError:
            time.sleep(1)
    proc.kill()
    sys.exit("Vault isn't reachable: is the vault-0 pod running? (kubectl -n platform get pods)")


def load_vaultlib():
    os.environ["VAULT_ADDR"] = f"http://127.0.0.1:{LOCAL_PORT}"
    sys.path.insert(0, str(REPO / "infrastructure/vault/scripts"))
    import vaultlib  # noqa: E402  (reads VAULT_ADDR when imported)

    return vaultlib


def rand(n=32):
    return secrets.token_urlsafe(n)


def app_secrets(env):
    pg, redis, mq, minio = rand(24), rand(24), rand(24), rand(32)
    return {
        "SECRET_KEY": rand(50),
        "POSTGRES_USER": "plane",
        "POSTGRES_PASSWORD": pg,
        "POSTGRES_DB": "plane",
        "DATABASE_URL": f"postgresql://plane:{pg}@plane-db:5432/plane",
        "REDIS_PASSWORD": redis,
        "REDIS_URL": f"redis://:{redis}@plane-redis:6379/",
        "RABBITMQ_USER": "plane",
        "RABBITMQ_PASSWORD": mq,
        "RABBITMQ_VHOST": "plane",
        "AWS_ACCESS_KEY_ID": f"eagleup-{env}",
        "AWS_SECRET_ACCESS_KEY": minio,
        "LIVE_SERVER_SECRET_KEY": rand(32),
        "DATA_ENCRYPTION_KEYS": "k1:" + base64.b64encode(secrets.token_bytes(32)).decode(),
        "BACKUP_ACCESS_KEY": f"backup-{env}",
        "BACKUP_SECRET_KEY": rand(32),
        "TELEGRAM_BOT_TOKEN": "",
        "TELEGRAM_BOT_USERNAME": "",
        "TELEGRAM_WEBHOOK_SECRET": rand(24),
    }


def policies():
    def read(*paths):
        return "\n".join(f'path "secret/data/{p}" {{\n  capabilities = ["read"]\n}}' for p in paths)

    return {
        "eagleup-qa": read("eagleup/qa/*", "eagleup/ci/dockerhub"),
        "eagleup-prod": read("eagleup/prod/*", "eagleup/ci/dockerhub"),
        "platform": read("eagleup/platform/*"),
        "ci": read("eagleup/ci/*"),
        # Argo CD: only the Git login, to read the repository
        "argocd": read("eagleup/ci/git"),
    }


ROLES = {  # role → (namespace, policy)
    "eagleup-qa": ("qa", "eagleup-qa"),
    "eagleup-prod": ("prod", "eagleup-prod"),
    "platform": ("platform", "platform"),
    "ci": ("jenkins", "ci"),
    "argocd": ("argocd", "argocd"),
}


def dockerhub_login():
    """The Docker Hub login: from the laptop's own Vault if it has it, else asked for."""
    try:
        out = subprocess.run(
            [sys.executable, "-c", (
                "import sys; sys.path.insert(0, 'infrastructure/vault/scripts'); import vaultlib as v, json;"
                "t = v.admin_login(); print(json.dumps(v.request('GET', 'secret/data/eagleup/ci/dockerhub', token=t)"
                "['data']['data']))")],
            cwd=REPO, capture_output=True, text=True, check=True, env={**os.environ, "VAULT_ADDR": "http://127.0.0.1:18200"},
        ).stdout
        return json.loads(out)
    except (subprocess.CalledProcessError, ValueError):
        user = input("Docker Hub username: ")
        return {"DOCKERHUB_USERNAME": user, "DOCKERHUB_TOKEN": getpass.getpass("Docker Hub access token: ")}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--unseal", action="store_true", help="only unseal (after a restart)")
    parser.add_argument("--git-username", default="", help="GitLab user for Jenkins' tag commits (VPS)")
    args = parser.parse_args()

    init_file = SECRETS_DIR / f"cluster-{kube_context()}-init.json"
    forward = port_forward()
    try:
        v = load_vaultlib()
        state = v.health()
        if not state.get("initialized"):
            init = v.request("PUT", "sys/init", {"secret_shares": 5, "secret_threshold": 3})
            # the same field names as the laptop's Vault setup (the CLI's) so vaultlib's helpers read both
            init["unseal_keys_b64"] = init["keys_base64"]
            init["threshold"] = 3
            v.write_private(init_file, json.dumps(init, indent=2))
            print(f"Vault initialised; unseal keys and root token saved to {init_file}")
        init = v.read_json(init_file)
        if not init:
            sys.exit(f"Vault is initialised but {init_file} is missing: unseal it with the keys its holders have")
        if v.health().get("sealed"):
            for key in init["unseal_keys_b64"][: init["threshold"]]:
                if not v.request("PUT", "sys/unseal", {"key": key}).get("sealed"):
                    break
        v.wait_until_active(120)
        print("Vault is unsealed")
        if args.unseal:
            return
        token = init["root_token"]
        req = lambda method, path, body=None, ok=(200, 204): v.request(method, path, body, token=token, ok=ok)

        mounts = req("GET", "sys/mounts")
        if "secret/" not in mounts.get("data", mounts):
            req("POST", "sys/mounts/secret", {"type": "kv", "options": {"version": "2"}})
        audits = req("GET", "sys/audit")
        if "file/" not in audits.get("data", audits):
            req("PUT", "sys/audit/file", {"type": "file", "options": {"file_path": "/vault/audit/audit.log"}})
        auths = req("GET", "sys/auth")
        if "kubernetes/" not in auths.get("data", auths):
            req("POST", "sys/auth/kubernetes", {"type": "kubernetes"})
        # Vault runs in the cluster: it checks service-account tokens with its own (chart: authDelegator)
        req("POST", "auth/kubernetes/config", {"kubernetes_host": "https://kubernetes.default.svc"})
        for name, policy in policies().items():
            req("PUT", f"sys/policies/acl/{name}", {"policy": policy})
        for role, (namespace, policy) in ROLES.items():
            req("POST", f"auth/kubernetes/role/{role}", {
                "bound_service_account_names": ["eagleup-vault"],
                "bound_service_account_namespaces": [namespace],
                "audience": "vault",
                "token_policies": [policy],
                "token_ttl": "1h",
                "token_max_ttl": "4h",
            })
        print("policies and Kubernetes roles written")

        def ensure(path, values):
            got = req("GET", f"secret/data/{path}", ok=(200, 404))
            if got.get("data"):
                print(f"  kept     secret/{path}")
                return got["data"]["data"]
            req("POST", f"secret/data/{path}", {"data": values})
            print(f"  created  secret/{path}")
            return values

        ensure("eagleup/qa/app", app_secrets("qa"))
        ensure("eagleup/prod/app", app_secrets("prod"))
        ensure("eagleup/platform/minio", {"MINIO_ROOT_USER": "platform-admin", "MINIO_ROOT_PASSWORD": rand(32)})
        ensure("eagleup/platform/grafana", {"admin-user": "admin", "admin-password": rand(24)})
        ensure("eagleup/ci/jenkins-admin", {"username": "admin", "password": rand(24)})
        ensure("eagleup/ci/git", {"GIT_USERNAME": args.git_username or "jenkins", "GIT_TOKEN": "local-git-server-needs-none"})
        got = req("GET", "secret/data/eagleup/ci/dockerhub", ok=(200, 404))
        if not got.get("data"):
            ensure("eagleup/ci/dockerhub", dockerhub_login())
        else:
            print("  kept     secret/eagleup/ci/dockerhub")
        # the Argo CD token for Jenkins is written by bootstrap.sh once Argo CD is up (argocd-token step)
        print("done")
    finally:
        forward.terminate()


if __name__ == "__main__":
    main()
