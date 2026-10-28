#!/usr/bin/env python3
"""Add or change keys in one of the cluster Vault's secrets, keeping the others. The Vault Secrets Operator brings the
change to the pods within a minute (and restarts the api, worker, beat-worker and live).

    python3 infrastructure/kubernetes/cluster/vault-set.py eagleup/qa/app TELEGRAM_API_ID=123 TELEGRAM_API_HASH=abc
    python3 infrastructure/kubernetes/cluster/vault-set.py eagleup/qa/app eagleup/prod/app KEY=value   # several secrets

Uses the root token saved by vault-bootstrap.py (laptop). On the VPS, use your own Vault login instead.
"""

import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("vault_bootstrap", Path(__file__).resolve().parent / "vault-bootstrap.py")
vb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vb)


def main():
    paths = [a for a in sys.argv[1:] if "=" not in a]
    values = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    if not paths or not values:
        sys.exit(__doc__)
    forward = vb.port_forward()
    try:
        v = vb.load_vaultlib()
        token = v.read_json(vb.SECRETS_DIR / f"cluster-{vb.kube_context()}-init.json")["root_token"]
        for path in paths:
            current = v.request("GET", f"secret/data/{path}", token=token, ok=(200, 404)).get("data") or {}
            data = {**(current.get("data") or {}), **values}
            v.request("POST", f"secret/data/{path}", {"data": data}, token=token)
            print(f"secret/{path}: set {', '.join(sorted(values))}")
    finally:
        forward.terminate()


if __name__ == "__main__":
    main()
