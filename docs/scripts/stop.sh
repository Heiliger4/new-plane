#!/usr/bin/env bash
# Stop everything ./docs/scripts/run.sh started: the app processes, the Docker containers and Jenkins (if it runs);
# Vault only with --with-vault, as it is shared.
#   ./docs/scripts/stop.sh              everything of this project
#   ./docs/scripts/stop.sh --with-vault the same, and Vault too
#   ./docs/scripts/stop.sh --app   only the app processes; the containers and Vault keep running (run.sh's Ctrl+C)
# Only processes running from this project folder are stopped, so other projects' servers are left alone. Needs no
# settings, so it works even when Vault is sealed or already stopped.
set -u

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT"

# PIDs whose command line matches $1 (extended regex) and whose working folder is inside this project
project_pids() {
  local pid cwd
  for pid in $(pgrep -f -- "$1" 2>/dev/null); do
    [ "$pid" = "$$" ] && continue
    cwd="$(readlink "/proc/$pid/cwd" 2>/dev/null)" || continue
    case "$cwd/" in "$PROJECT_ROOT"/*) echo "$pid" ;; esac
  done
}

# Stop matching processes: politely first (TERM), then force (KILL) whatever is still running after 10 seconds
stop_processes() {
  local label="$1" pattern="$2" pids
  pids="$(project_pids "$pattern")"
  [ -z "$pids" ] && return 0
  echo "   $label"
  kill $pids 2>/dev/null || true
  for _ in $(seq 1 20); do
    pids="$(for pid in $pids; do kill -0 "$pid" 2>/dev/null && echo "$pid"; done)"
    [ -z "$pids" ] && return 0
    sleep 0.5
  done
  kill -9 $pids 2>/dev/null || true
}

echo "🛑 Stopping the app processes..."
[ "${1:-}" = "--app" ] || stop_processes "run.sh" "docs/scripts/run\.sh$"
stop_processes "web, admin & space dev servers" "pnpm .*dev|turbo run dev|react-router.* dev --|(^|/)vite( |$)"
stop_processes "web app, Super Admin & public pages (production builds, run.sh --prod)" "serve-static\.mjs|react-router-serve"
stop_processes "API" "manage\.py runserver"
stop_processes "Telegram bot" "manage\.py telegram_bot"
stop_processes "background jobs (Celery)" "celery -A plane"
stop_processes "live server" "^node (--env-file(-if-exists)?=\.env )?\.$|tsdown --watch"
stop_processes "Jenkins starter" "infrastructure/jenkins/scripts/start\.py"
stop_processes "Vault setting loaders" "infrastructure/vault/scripts/vault-run\.py"
[ "${1:-}" = "--app" ] && exit 0

echo "🐳 Stopping the Docker containers..."
containers="$(docker ps -q --filter label=com.docker.compose.project=eagleup 2>/dev/null)"
[ -n "$containers" ] && docker stop $containers >/dev/null && echo "   Postgres, Redis, RabbitMQ, MinIO, pgAdmin, RedisInsight"
if [ -n "$(docker ps -q --filter name=^eagleup-telegram-bot-api$ 2>/dev/null)" ]; then
  docker stop eagleup-telegram-bot-api >/dev/null && echo "   Telegram Bot API server"
fi
jenkins="$(docker ps -q --filter label=com.docker.compose.project=eagleup-jenkins 2>/dev/null)"
[ -n "$jenkins" ] && docker stop $jenkins >/dev/null && echo "   Jenkins and its Docker daemon"

# Vault is shared with the older copy of the project (/home/zero/Videos/plane-custom reads its settings there too), so
# it keeps running unless asked: --with-vault stops it (sealed again; run.sh unseals it next time)
if [ "${1:-}" = "--with-vault" ]; then
  echo "🔐 Stopping Vault..."
  docker compose -f infrastructure/vault/compose.yml stop >/dev/null 2>&1 || true
fi

busy=""
for port in 13000 13001 13002 13100 18000 15050 15540 18080 18081; do
  ss -ltn "sport = :$port" 2>/dev/null | grep -q LISTEN && busy="$busy $port"
done
echo ""
if [ -n "$busy" ]; then
  echo "⚠️  Still in use by something outside this project (left alone):$busy"
  echo "   See what: ss -ltnp | grep -E ':($(echo $busy | tr ' ' '|')) '"
else
  echo "✅ Everything stopped."
fi
