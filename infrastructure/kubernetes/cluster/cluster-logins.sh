#!/usr/bin/env bash
# Prints the logins of the Kubernetes cluster (kind "eagleup") as a Markdown section, read from the cluster's Secrets
# (which the Vault Secrets Operator fills from Vault). `docs/scripts/run.sh logins` appends it to
# docs/scripts/LOCAL-ACCESS.md (git-ignored, readable by you only). Prints nothing if the cluster isn't there.
set -uo pipefail
cd "$(dirname "$0")/../../.."
CTX=kind-eagleup
kubectl config get-contexts "$CTX" >/dev/null 2>&1 || exit 0
k() { kubectl --context "$CTX" "$@" 2>/dev/null; }
secret() { k -n "$1" get secret "$2" -o jsonpath="{.data.$3}" | base64 -d 2>/dev/null; }
md() { printf '| %s | %s | %s | %s |\n' "$1" "$2" "${3:+\`$3\`}" "${4:+\`$4\`}"; }
INIT=infrastructure/vault/.secrets/cluster-$CTX-init.json
ROOT_TOKEN=$( [ -f "$INIT" ] && python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['root_token'])" "$INIT")

echo ""
echo "## Kubernetes cluster (kind \"eagleup\": QA, prod, Argo CD, Jenkins, Grafana)"
echo ""
echo "Read from the cluster on $(date "+%Y-%m-%d %H:%M") (the Secrets come from the cluster's Vault). Addresses ending in"
echo "\`.localhost\` work in any browser on this PC. For the ones marked *port-forward*, run the command first and keep it open."
echo ""
echo "| Service | Address | Username | Password |"
echo "|---|---|---|---|"
md "QA app (EagleUp, its own accounts; first admin: /super-admin/)" "http://qa.eagleup.localhost" "the account you create" ""
md "Prod app (EagleUp, its own accounts; first admin: /super-admin/)" "http://eagleup.localhost" "the account you create" ""
md "Argo CD" "http://argocd.eagleup.localhost" "admin" "$(secret argocd argocd-initial-admin-secret password)"
md "Jenkins" "http://jenkins.eagleup.localhost" "$(secret jenkins jenkins-admin username)" "$(secret jenkins jenkins-admin password)"
md "Grafana" "http://grafana.eagleup.localhost" "$(secret platform grafana-admin admin-user)" "$(secret platform grafana-admin admin-password)"
md "Vault (cluster), *port-forward*: kubectl -n platform port-forward svc/vault 8200 → http://127.0.0.1:8200/ui, method Token" "http://127.0.0.1:8200/ui" "(token)" "$ROOT_TOKEN"
md "Platform MinIO (backups), *port-forward*: kubectl -n platform port-forward svc/minio 9001 → console" "http://127.0.0.1:9001" "$(secret platform minio-root MINIO_ROOT_USER)" "$(secret platform minio-root MINIO_ROOT_PASSWORD)"
for env in qa prod; do
  md "$env Postgres, *port-forward*: kubectl -n $env port-forward svc/plane-db 15432:5432 (database $(secret $env eagleup-secrets POSTGRES_DB))" "localhost:15432" "$(secret $env eagleup-secrets POSTGRES_USER)" "$(secret $env eagleup-secrets POSTGRES_PASSWORD)"
  md "$env RabbitMQ, *port-forward*: kubectl -n $env port-forward svc/plane-mq 15672:5672 (vhost $(secret $env eagleup-secrets RABBITMQ_VHOST))" "localhost:15672" "$(secret $env eagleup-secrets RABBITMQ_USER)" "$(secret $env eagleup-secrets RABBITMQ_PASSWORD)"
  md "$env Redis, *port-forward*: kubectl -n $env port-forward svc/plane-redis 16380:6379" "localhost:16380" "(none)" "$(secret $env eagleup-secrets REDIS_PASSWORD)"
  md "$env MinIO (uploads), *port-forward*: kubectl -n $env port-forward svc/plane-minio 19001:9000" "http://127.0.0.1:19001" "$(secret $env eagleup-secrets AWS_ACCESS_KEY_ID)" "$(secret $env eagleup-secrets AWS_SECRET_ACCESS_KEY)"
done
echo ""
echo "Vault's unseal keys and root token: \`$INIT\` (after a reboot: \`python3 infrastructure/kubernetes/cluster/vault-bootstrap.py --unseal\`)."
