#!/usr/bin/env bash
# Run the whole app on this PC (after ./docs/scripts/setup.sh), each part with its settings from Vault:
#   ./docs/scripts/run.sh        Vault, Postgres, Redis, RabbitMQ, MinIO, the API, background jobs, the Telegram bot,
#                                the live server, the web app, Super Admin, pgAdmin and RedisInsight, and prints every
#                                service's login. Ctrl+C stops the app processes.
#   ./docs/scripts/run.sh logins every service's address and login again (they are printed at the start too)
#   ./docs/scripts/stop.sh       stop everything it started, containers and Vault included
set -u

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT"
VAULT_RUN="python3 $PROJECT_ROOT/infrastructure/vault/scripts/vault-run.py"
COMPOSE="docker compose -f infrastructure/docker/compose/local.yml"
LOGS="$PROJECT_ROOT/apps/api/logs"

# ── logins ───────────────────────────────────────────────────────────────────────────────────────────────────────
# Every service's address and login, read from Vault (nothing is stored on disk). This PC only: everything listens on
# 127.0.0.1. Don't paste them anywhere.
print_logins() {
  VAULT_ADMIN_PASSWORD="$(python3 -c "import json; print(json.load(open('infrastructure/vault/.secrets/admin.json'))['password'])")" \
    $VAULT_RUN docker-stack -- bash -c '
    row() { printf "  %-14s %-34s %s\n" "$1" "$2" "$3"; }
    echo ""
    echo "=========================================================================================================="
    echo "🔑 LOGINS (from Vault; this PC only)"
    echo "=========================================================================================================="
    row "Web app"      "http://localhost:3000"              "your Eaglelion account"
    row "Super Admin"  "http://localhost:3001/super-admin/" "the instance admin"
    row "Vault"        "http://127.0.0.1:8200/ui"           "Method: Username   user: admin   password: $VAULT_ADMIN_PASSWORD"
    row "MinIO"        "http://localhost:9090"              "user: $AWS_ACCESS_KEY_ID   password: $AWS_SECRET_ACCESS_KEY   bucket: $AWS_S3_BUCKET_NAME"
    row "RabbitMQ"     "http://localhost:15672"             "user: $RABBITMQ_USER   password: $RABBITMQ_PASSWORD"
    row "pgAdmin"      "http://localhost:5050"              "email: $PGADMIN_DEFAULT_EMAIL   password: $PGADMIN_DEFAULT_PASSWORD"
    row ""             "  add the database there:"          "host plane-db   port 5432   database $POSTGRES_DB   user $POSTGRES_USER   password $POSTGRES_PASSWORD"
    row "Postgres"     "localhost:5433"                     "database: $POSTGRES_DB   user: $POSTGRES_USER   password: $POSTGRES_PASSWORD"
    row ""             "  or in the terminal:"              "docker exec -it plane-custom-plane-db-1 psql -U $POSTGRES_USER $POSTGRES_DB   (then \\dt)"
    row "RedisInsight" "http://localhost:5540"              "add the database: host plane-redis   port 6379   password $REDIS_PASSWORD"
    row "Redis"        "localhost:6379"                     "password: $REDIS_PASSWORD"
    echo "=========================================================================================================="
    echo "  Again later: ./docs/scripts/run.sh logins     Jenkins (not started here): its password is in Vault, secret/eaglelion/local/jenkins"
    echo ""
  '
}

if [ "${1:-}" = "logins" ]; then
  python3 infrastructure/vault/scripts/start.py >/dev/null 2>&1
  print_logins
  exit 0
fi

# ── run ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
set -e
if [ ! -f infrastructure/vault/.secrets/init.json ] || [ ! -x apps/api/.venv/bin/python ]; then
  echo "This PC isn't set up yet: run ./docs/scripts/setup.sh first."
  exit 1
fi

# Ctrl+C or termination: stop the app processes started below (the containers and Vault keep running)
trap 'echo ""; kill $(jobs -p) 2>/dev/null || true; "$PROJECT_ROOT/docs/scripts/stop.sh" --app; exit 0' INT TERM

echo "🔐 Starting and unsealing Vault..."
python3 infrastructure/vault/scripts/start.py >/dev/null

echo "🐳 Starting Postgres, Redis, RabbitMQ and MinIO..."
$VAULT_RUN --files docker-stack,api -- $COMPOSE up -d plane-db plane-redis plane-mq plane-minio

mkdir -p "$LOGS"
# the database and Redis browsers are extras, started in the background: the first time their images take a few
# minutes to download, and a busy port must not stop the app from starting
echo "🗄️  Starting pgAdmin and RedisInsight in the background (log: apps/api/logs/db-browsers.log)..."
# each on its own, so one slow download doesn't hold up the other
: >"$LOGS/db-browsers.log"
for service in plane-pgadmin plane-redisinsight; do
  ($VAULT_RUN --files docker-stack,api -- $COMPOSE up -d --no-deps "$service") >>"$LOGS/db-browsers.log" 2>&1 &
done
echo "🐍 Starting the API..."
(cd apps/api && exec $VAULT_RUN api -- .venv/bin/python manage.py runserver 127.0.0.1:8000) >"$LOGS/api.log" 2>&1 &
sleep 2

# background jobs (KPI scoring, points, emails) and the schedule that triggers the periodic ones
echo "⚙️  Starting the background jobs..."
(cd apps/api && exec $VAULT_RUN api -- .venv/bin/celery -A plane worker -l info --concurrency=1) >"$LOGS/celery-worker.log" 2>&1 &
(cd apps/api && exec $VAULT_RUN api -- .venv/bin/celery -A plane beat -l info) >"$LOGS/celery-beat.log" 2>&1 &

# Self-hosted Telegram Bot API server (infrastructure/docker/telegram-bot-api): reaches Telegram's data centres
# directly, so the bot works where api.telegram.org is blocked. Runs when TELEGRAM_API_ID/HASH are set; localhost only.
$VAULT_RUN api -- bash -c '
  if [ -n "${TELEGRAM_API_ID:-}" ] && docker image inspect eaglelion-telegram-bot-api:local >/dev/null 2>&1; then
    echo "🛰️  Starting the Telegram Bot API server..."
    docker rm -f eaglelion-telegram-bot-api >/dev/null 2>&1 || true
    docker run -d --name eaglelion-telegram-bot-api \
      --restart unless-stopped -p 127.0.0.1:8081:8081 -e TELEGRAM_API_ID -e TELEGRAM_API_HASH \
      -v eaglelion_telegram_bot_api:/var/lib/telegram-bot-api eaglelion-telegram-bot-api:local >/dev/null
  fi'

# the Telegram bot (mention notifications) polls Telegram for "Start" presses; it stops at once without a bot token
echo "📨 Starting the Telegram bot..."
(cd apps/api && exec $VAULT_RUN api -- .venv/bin/python manage.py telegram_bot) >"$LOGS/telegram-bot.log" 2>&1 &

# the live server keeps the pages editor connected (without it pages show "Connection lost")
echo "📝 Starting the live server..."
(cd apps/live && pnpm build >/dev/null && LIVE_LISTEN_HOST=127.0.0.1 exec $VAULT_RUN live -- node .) >"$LOGS/live.log" 2>&1 &

print_logins
echo "📄 Logs: apps/api/logs/     🛑 Stop: Ctrl+C (the app only) or ./docs/scripts/stop.sh (everything)"
echo ""

$VAULT_RUN web,admin -- pnpm --filter=web --filter=admin dev &
wait
