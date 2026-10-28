#!/usr/bin/env python3
"""Hand out the access that can only be made once the platform runs. Safe to run again.

    python3 infrastructure/kubernetes/cluster/platform-access.py

  1. Argo CD: a read-only API token for Jenkins' "jenkins" account (it waits for rollouts with it, nothing else),
     stored in Vault at secret/eagleup/ci/argocd, from where it reaches Jenkins.
  2. The platform MinIO: one user per environment for the backups (backup-qa, backup-prod), each allowed to write and
     read only its own folder of the "backups" bucket. Their keys are already in secret/eagleup/<env>/app.
"""

import base64
import importlib.util
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("vault_bootstrap", HERE / "vault-bootstrap.py")
vb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vb)


def kubectl(*args, input=None):
    result = subprocess.run(["kubectl", *args], input=input, capture_output=True, text=True)
    if result.returncode:
        sys.stderr.write(result.stderr)
        result.check_returncode()
    return result.stdout


def wait_for(description, check, minutes=60):
    deadline = time.time() + minutes * 60
    while True:
        try:
            if check():
                return
        except subprocess.CalledProcessError:
            pass
        if time.time() > deadline:
            sys.exit(f"timed out waiting for {description}")
        time.sleep(10)


def argocd_token():
    """A token for the jenkins account, through the Argo CD API (port-forwarded), signed in as admin."""
    password = base64.b64decode(kubectl("-n", "argocd", "get", "secret", "argocd-initial-admin-secret",
                                        "-o", "jsonpath={.data.password}")).decode()
    forward = subprocess.Popen(["kubectl", "-n", "argocd", "port-forward", "svc/argocd-server", "18211:80"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)

        def call(method, path, body=None, token=None):
            req = urllib.request.Request(f"http://127.0.0.1:18211{path}", method=method,
                                         data=json.dumps(body).encode() if body is not None else None)
            req.add_header("Content-Type", "application/json")
            if token:
                req.add_header("Authorization", f"Bearer {token}")
            # the address is our own port-forward to Argo CD, never taken from a request
            # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
            with urllib.request.urlopen(req, timeout=30) as response:
                return json.loads(response.read() or b"{}")

        session = call("POST", "/api/v1/session", {"username": "admin", "password": password})["token"]
        return call("POST", "/api/v1/account/jenkins/token", {"name": "jenkins-pipeline"}, token=session)["token"]
    finally:
        forward.terminate()


def main():
    forward = vb.port_forward()
    try:
        v = vb.load_vaultlib()
        init = v.read_json(vb.SECRETS_DIR / f"cluster-{vb.kube_context()}-init.json")
        token = init["root_token"]
        req = lambda method, path, body=None, ok=(200, 204): v.request(method, path, body, token=token, ok=ok)

        # 1. Argo CD token for Jenkins
        existing = req("GET", "secret/data/eagleup/ci/argocd", ok=(200, 404))
        if existing.get("data"):
            print("  kept     secret/eagleup/ci/argocd")
        else:
            wait_for("Argo CD", lambda: kubectl("-n", "argocd", "get", "secret", "argocd-initial-admin-secret"))
            req("POST", "secret/data/eagleup/ci/argocd", {"data": {"ARGOCD_TOKEN": argocd_token()}})
            print("  created  secret/eagleup/ci/argocd (read-only token for Jenkins)")

        # 2. MinIO backup users
        wait_for("the platform MinIO", lambda: "true" in kubectl(
            "-n", "platform", "get", "pod", "minio-0", "-o", "jsonpath={.status.containerStatuses[0].ready}"))
        root = req("GET", "secret/data/eagleup/platform/minio")["data"]["data"]
        script = ["set -e", "export MC_CONFIG_DIR=/tmp/mc",
                  f"mc alias set local http://127.0.0.1:9000 '{root['MINIO_ROOT_USER']}' '{root['MINIO_ROOT_PASSWORD']}' >/dev/null",
                  "mc mb --ignore-existing local/backups >/dev/null"]
        for env in ("qa", "prod"):
            app = req("GET", f"secret/data/eagleup/{env}/app")["data"]["data"]
            policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {"Effect": "Allow", "Action": ["s3:GetBucketLocation"], "Resource": ["arn:aws:s3:::backups"]},
                    {"Effect": "Allow", "Action": ["s3:ListBucket"], "Resource": ["arn:aws:s3:::backups"],
                     "Condition": {"StringLike": {"s3:prefix": [f"{env}/*", f"{env}"]}}},
                    {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"],
                     "Resource": [f"arn:aws:s3:::backups/{env}/*"]},
                ],
            }
            script += [
                f"cat > /tmp/backup-{env}.json <<'EOF'\n{json.dumps(policy)}\nEOF",
                f"mc admin policy create local backup-{env} /tmp/backup-{env}.json >/dev/null",
                f"mc admin user add local '{app['BACKUP_ACCESS_KEY']}' '{app['BACKUP_SECRET_KEY']}' >/dev/null",
                f"mc admin policy attach local backup-{env} --user '{app['BACKUP_ACCESS_KEY']}' >/dev/null 2>&1 || true",
            ]
        script.append("echo backup users ready")
        print("  " + kubectl("-n", "platform", "exec", "-i", "minio-0", "--", "sh", input="\n".join(script) + "\n").strip())
    finally:
        forward.terminate()


if __name__ == "__main__":
    main()
