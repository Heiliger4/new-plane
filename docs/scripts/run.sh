#!/usr/bin/env bash
# Run the whole app on this PC (after ./docs/scripts/setup.sh), each part with its settings from Vault:
#   ./docs/scripts/run.sh        Vault, Postgres, Redis, RabbitMQ, MinIO, the API, background jobs, the Telegram bot,
#                                the live server, the web app, Super Admin, the public pages (space), pgAdmin and
#                                RedisInsight, and prints every service's address, port and where its login comes from
#                                (no passwords). Ctrl+C stops the app processes.
#                                --with-jenkins also starts Jenkins (CI) in the background; it's off by default (a
#                                server doesn't need it, and its builds take most of the memory).
#                                Already running: it says so and stops; --restart stops the app processes first.
#                                --prod serves the web app, Super Admin and the public pages from production builds
#                                (what a server must use: a development server runs code sent to it): built at start
#                                (a few minutes), then pages load from a few compressed files.
#   ./docs/scripts/run.sh logins the same table with the logins and passwords from Vault, also written to
#                                docs/scripts/LOCAL-ACCESS.md (git-ignored, readable by you only)
#   ./docs/scripts/run.sh services [both|eagleup|plane-custom] [--no-secrets]
#                                every service of both copies on this PC, numbered, with logins and status
#   ./docs/scripts/stop.sh       stop everything it started (Vault only with --with-vault)
set -u

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT"
# Jenkins (CI) starts only with --with-jenkins
WITH_JENKINS=0
[[ " $* " == *" --with-jenkins "* ]] && WITH_JENKINS=1
VAULT_RUN="python3 $PROJECT_ROOT/infrastructure/vault/scripts/vault-run.py"
COMPOSE="docker compose -f infrastructure/docker/compose/local.yml"
LOGS="$PROJECT_ROOT/apps/api/logs"
# the seed app (seed/: a new workspace's starter project, the demo seeds) lives at the repo root, outside the API
export PYTHONPATH="$PROJECT_ROOT${PYTHONPATH:+:$PYTHONPATH}"

# ── addresses and logins ─────────────────────────────────────────────────────────────────────────────────────────
# Everything run.sh starts or uses, on this PC only (it all listens on localhost). print_services shows each address,
# port and where its login comes from, never a secret value (terminal output may end up in logs); `run.sh logins`
# reads the values from Vault (read-only), shows them and writes them to docs/scripts/LOCAL-ACCESS.md (git-ignored,
# readable by you only). Don't paste them anywhere.
ACCESS_FILE="$PROJECT_ROOT/docs/scripts/LOCAL-ACCESS.md"
LINE="=================================================================================================================================="

print_services() {
  row() { printf "  %-24s %-38s %-17s %s\n" "$1" "$2" "$3" "$4"; }
  echo ""
  echo "$LINE"
  echo "🌐 SERVICES (this PC only)"
  echo "$LINE"
  row "SERVICE" "ADDRESS" "PORT" "LOGIN"
  row "Web app" "http://localhost:13000" "13000" "your Eaglelion account (demo accounts: seed/credentials.md)"
  row "Super Admin" "http://localhost:13001/super-admin/" "13001" "the instance admin (made here on a new database)"
  row "Space (public pages)" "http://localhost:13002/spaces/" "13002" "none: published boards and pages"
  row "Live (pages editor)" "http://localhost:13100/live/health" "13100" "none: the web app connects to it"
  row "API" "http://localhost:18000/api/instances/" "18000" "your Eaglelion account or an API token (no home page)"
  row "Background jobs" "Celery worker + beat (no web page)" "-" "none (logs: apps/api/logs/)"
  row "Telegram bot" "polls Telegram (no web page)" "-" "off unless this copy has its own TELEGRAM_BOT_TOKEN in Vault (api)"
  row "Vault UI" "http://127.0.0.1:18200/ui" "18200" "Username admin; infrastructure/vault/.secrets/admin.json"
  row "MinIO console" "http://localhost:19090" "19090 (S3 19000)" "Vault docker-stack: AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY"
  row "RabbitMQ management" "http://localhost:25673" "25673 (AMQP 25672)" "Vault docker-stack: RABBITMQ_USER / RABBITMQ_PASSWORD"
  row "pgAdmin" "http://localhost:15050" "15050" "Vault docker-stack: PGADMIN_DEFAULT_EMAIL / PGADMIN_DEFAULT_PASSWORD"
  row "Postgres" "localhost:15433" "15433" "Vault docker-stack: POSTGRES_USER / POSTGRES_PASSWORD"
  row "RedisInsight" "http://localhost:15540" "15540" "none; add the database plane-redis:6379 with REDIS_PASSWORD"
  row "Redis (Valkey)" "localhost:16379" "16379" "Vault docker-stack: REDIS_PASSWORD"
  if [[ "$WITH_JENKINS" == 1 ]]; then
    row "Jenkins (CI)" "http://127.0.0.1:18080" "18080" "user admin; Vault secret/eaglelion/local/jenkins"
  fi
  echo "$LINE"
  if [[ "$WITH_JENKINS" == 1 ]]; then
    echo "  Jenkins starts in the background and takes a few minutes (log: apps/api/logs/jenkins.log)"
  fi
  echo "  Passwords: ./docs/scripts/run.sh logins (shows them and writes docs/scripts/LOCAL-ACCESS.md, private to you)"
  echo ""
}

print_logins() {
  # Jenkins' login is a Vault-only setting (made by its first start): read it, never create it here
  jenkins_setting() {
    python3 -c "
import sys
sys.path.insert(0, 'infrastructure/vault/scripts')
from vaultlib import VaultError, admin_login, read_settings
try:
    print(read_settings('jenkins', admin_login()).get(sys.argv[1], ''))
except VaultError:
    print('')
" "$1" 2>/dev/null
  }
  # the app's own accounts (their passwords are hashed in the database, so never shown): instance admins, and every
  # active account that isn't a seed one
  app_accounts() {
    (cd apps/api && $VAULT_RUN api -- .venv/bin/python manage.py shell -c "
from plane.db.models import User
from plane.license.models import InstanceAdmin
try:
    from seed.lib.cleanup import is_seed_email
except ImportError:
    is_seed_email = lambda email: False
admins = sorted(set(InstanceAdmin.objects.values_list('user__email', flat=True)))
people = sorted(u.email for u in User.objects.filter(is_active=True, is_bot=False) if not is_seed_email(u.email) or u.email in admins)
print('ADMINS=' + ', '.join(admins))
print('USERS=' + ', '.join(people))
" 2>/dev/null)
  }
  local accounts
  accounts="$(app_accounts)"
  APP_ADMINS="$(sed -n 's/^ADMINS=//p' <<<"$accounts")" APP_USERS="$(sed -n 's/^USERS=//p' <<<"$accounts")" \
  JENKINS_ADMIN_USER="$(jenkins_setting JENKINS_ADMIN_USER)" JENKINS_ADMIN_PASSWORD="$(jenkins_setting JENKINS_ADMIN_PASSWORD)" \
  VAULT_ADMIN_USER="$(python3 -c "import json; print(json.load(open('infrastructure/vault/.secrets/admin.json'))['username'])")" \
  VAULT_ADMIN_PASSWORD="$(python3 -c "import json; print(json.load(open('infrastructure/vault/.secrets/admin.json'))['password'])")" \
    APP_ADMINS="$APP_ADMINS" APP_USERS="$APP_USERS" ACCESS_FILE="$ACCESS_FILE" LINE="$LINE" SEED_CREDENTIALS="$PROJECT_ROOT/seed/credentials.md" \
    $VAULT_RUN docker-stack -- bash -c '
    row() { printf "  %-24s %-38s %-17s %s\n" "$1" "$2" "$3" "$4"; }
    md() { printf "| %s | %s | %s | %s | %s |\n" "$1" "$2" "$3" "${4:+\`$4\`}" "${5:+\`$5\`}"; }
    echo ""
    echo "$LINE"
    echo "🔑 LOGINS (from Vault; this PC only)"
    echo "$LINE"
    row "Web app" "http://localhost:13000" "13000" "your Eaglelion account (demo accounts: seed/credentials.md)"
    row "Super Admin" "http://localhost:13001/super-admin/" "13001" "the instance admin"
    row "Vault UI" "http://127.0.0.1:18200/ui" "18200" "Method: Username   user: $VAULT_ADMIN_USER   password: $VAULT_ADMIN_PASSWORD"
    row "MinIO console" "http://localhost:19090" "19090 (S3 19000)" "user: $AWS_ACCESS_KEY_ID   password: $AWS_SECRET_ACCESS_KEY   bucket: $AWS_S3_BUCKET_NAME"
    row "RabbitMQ management" "http://localhost:25673" "25673 (AMQP 25672)" "user: $RABBITMQ_USER   password: $RABBITMQ_PASSWORD"
    row "pgAdmin" "http://localhost:15050" "15050" "email: $PGADMIN_DEFAULT_EMAIL   password: $PGADMIN_DEFAULT_PASSWORD"
    row "" "  add the database there:" "" "host plane-db   port 5432   database $POSTGRES_DB   user $POSTGRES_USER   password $POSTGRES_PASSWORD"
    row "Postgres" "localhost:15433" "15433" "database: $POSTGRES_DB   user: $POSTGRES_USER   password: $POSTGRES_PASSWORD"
    row "" "  or in the terminal:" "" "docker exec -it eagleup-plane-db-1 psql -U $POSTGRES_USER $POSTGRES_DB   (then \\dt)"
    row "RedisInsight" "http://localhost:15540" "15540" "add the database: host plane-redis   port 6379   password $REDIS_PASSWORD"
    row "Redis (Valkey)" "localhost:16379" "16379" "password: $REDIS_PASSWORD"
    row "Jenkins (CI)" "http://127.0.0.1:18080" "18080" "user: ${JENKINS_ADMIN_USER:-not made yet}   password: ${JENKINS_ADMIN_PASSWORD:-not made yet (Jenkins makes it at its first start)}"
    echo "$LINE"
    # the same, in a file only you can read (git-ignored), made again on every `run.sh logins`
    umask 077
    {
      echo "# Local access"
      echo ""
      echo "Made by \`./docs/scripts/run.sh logins\` from Vault on $(date "+%Y-%m-%d %H:%M"). This PC only: git-ignored, readable"
      echo "by you only. Never commit or share it; run \`run.sh logins\` again to refresh it after a setting changes."
      echo ""
      echo "Where each login lives in Vault: Jenkins in \`secret/eaglelion/local/jenkins\` (JENKINS_ADMIN_USER, JENKINS_ADMIN_PASSWORD);"
      echo "MinIO, RabbitMQ, pgAdmin, Postgres and Redis in \`secret/eaglelion/local/docker-stack\` (AWS_ACCESS_KEY_ID /"
      echo "AWS_SECRET_ACCESS_KEY, RABBITMQ_USER / RABBITMQ_PASSWORD, PGADMIN_DEFAULT_EMAIL / PGADMIN_DEFAULT_PASSWORD,"
      echo "POSTGRES_USER / POSTGRES_PASSWORD, REDIS_PASSWORD). The web app, Super Admin and API accounts are the app'"'"'s own."
      echo ""
      echo "| Service | Address | Port | Username | Password |"
      echo "|---|---|---|---|---|"
      md "Web app" "http://localhost:13000" "13000" "${APP_USERS:-none yet}" "the password you set in the app (forgotten: cd apps/api, then manage.py reset_password <email> via vault-run.py api)"
      md "Super Admin (instance admins)" "http://localhost:13001/super-admin/" "13001" "${APP_ADMINS:-none yet: made here on a new database}" "the password you set in the app (forgotten: cd apps/api, then manage.py reset_password <email> via vault-run.py api)"
      md "Space (public pages; signing in only to comment, react or vote)" "http://localhost:13002/spaces/" "13002" "${APP_USERS:-none yet}" "the password you set in the app (forgotten: cd apps/api, then manage.py reset_password <email> via vault-run.py api)"
      md "Live (pages editor)" "http://localhost:13100/live/health" "13100" "no login (uses your web-app session)" ""
      md "API (no home page: this is the instance info)" "http://localhost:18000/api/instances/" "18000" "${APP_USERS:-none yet}" "the password you set in the app (forgotten: cd apps/api, then manage.py reset_password <email> via vault-run.py api), or an API token"
      md "Vault UI (method: Username; this login is in infrastructure/vault/.secrets/admin.json, not in Vault)" "http://127.0.0.1:18200/ui" "18200" "$VAULT_ADMIN_USER" "$VAULT_ADMIN_PASSWORD"
      md "MinIO console (bucket $AWS_S3_BUCKET_NAME)" "http://localhost:19090" "19090 (S3 API 19000)" "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY"
      md "RabbitMQ management" "http://localhost:25673" "25673 (AMQP 25672)" "$RABBITMQ_USER" "$RABBITMQ_PASSWORD"
      md "pgAdmin: use these to log in to pgAdmin" "http://localhost:15050" "15050" "$PGADMIN_DEFAULT_EMAIL" "$PGADMIN_DEFAULT_PASSWORD"
      md "Postgres (database $POSTGRES_DB): use these when registering the server in pgAdmin (host plane-db, port 5432; already listed as \"Eaglelion (local)\")" "localhost:15433" "15433" "$POSTGRES_USER" "$POSTGRES_PASSWORD"
      md "RedisInsight: no login; add the database host plane-redis, port 6379, no username, this password" "http://localhost:15540" "15540" "(none: Redis has no username)" "$REDIS_PASSWORD"
      md "Redis (Valkey): a password only (Redis calls it the default user)" "localhost:16379" "16379" "(none: Redis has no username)" "$REDIS_PASSWORD"
      md "Jenkins (CI; started by run.sh)" "http://127.0.0.1:18080" "18080" "${JENKINS_ADMIN_USER:-not made yet}" "${JENKINS_ADMIN_PASSWORD:-not made yet: Jenkins makes it in Vault at its first start}"
      echo ""
      if [ -f "$SEED_CREDENTIALS" ]; then
        echo "Demo and seed accounts for the web app: \`seed/credentials.md\`."
      else
        echo "Demo and seed accounts: none yet (\`./seed/run.sh all\` makes them, in \`seed/credentials.md\`)."
      fi
    } >"$ACCESS_FILE"
    chmod 600 "$ACCESS_FILE"
    echo "  Saved to docs/scripts/LOCAL-ACCESS.md (readable by you only, git-ignored)."
    echo ""
  '
  # the Kubernetes cluster's logins (QA, prod, Argo CD, Jenkins, Grafana), if the kind cluster is there
  "$PROJECT_ROOT/infrastructure/kubernetes/cluster/cluster-logins.sh" >>"$ACCESS_FILE"
}

# every service of both copies on this PC (eagleup and plane-custom), numbered, with logins and status
if [ "${1:-}" = "services" ]; then
  shift
  exec "$PROJECT_ROOT/docs/scripts/services.sh" "$@"
fi

if [ "${1:-}" = "logins" ]; then
  python3 infrastructure/vault/scripts/start.py >/dev/null 2>&1
  print_services
  print_logins
  exit 0
fi

# ── run ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
set -e
# the app's own ports: one copy of the app at a time (a second run.sh would only find them taken)
APP_PORTS="13000 13001 13002 13100 18000"
running_here() {
  local port pid
  for port in $APP_PORTS; do
    for pid in $(ss -ltnpH "sport = :$port" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2); do
      case "$(readlink "/proc/$pid/cwd" 2>/dev/null)/" in "$PROJECT_ROOT"/*) return 0 ;; esac
    done
  done
  return 1
}
if [[ " $* " == *" --restart "* ]]; then
  "$PROJECT_ROOT/docs/scripts/stop.sh" --app
elif running_here; then
  echo "The app is already running from this folder (ports $APP_PORTS): open the links below, or restart it with"
  echo "  ./docs/scripts/run.sh --restart      (or stop it with ./docs/scripts/stop.sh)"
  print_services
  exit 0
fi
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
# Jenkins (CI) only when asked (--with-jenkins): its first start builds its image (several minutes), and its builds
# need most of the memory. --no-jenkins, from when it started by default, is still accepted and changes nothing.
if [[ "$WITH_JENKINS" == 1 ]]; then
  echo "🧰 Starting Jenkins in the background (log: apps/api/logs/jenkins.log)..."
  python3 infrastructure/jenkins/scripts/start.py >"$LOGS/jenkins.log" 2>&1 &
fi

# a new or older database is brought up to date first, and the instance registered (Super Admin needs it); both do
# nothing when there is nothing to do
echo "🗃️  Updating the database..."
(cd apps/api && $VAULT_RUN api -- .venv/bin/python manage.py migrate --noinput >"$LOGS/migrate.log" 2>&1 &&
  $VAULT_RUN api -- .venv/bin/python manage.py register_instance "$(cat /etc/machine-id 2>/dev/null || hostname | sha256sum | cut -c1-64)" >>"$LOGS/migrate.log" 2>&1 &&
  $VAULT_RUN api -- .venv/bin/python manage.py configure_instance >>"$LOGS/migrate.log" 2>&1) ||
  { echo "✗ the database update failed: $LOGS/migrate.log"; exit 1; }

echo "🐍 Starting the API..."
(cd apps/api && exec $VAULT_RUN api -- .venv/bin/python manage.py runserver 127.0.0.1:18000) >"$LOGS/api.log" 2>&1 &
sleep 2

# background jobs (KPI scoring, points, emails) and the schedule that triggers the periodic ones
echo "⚙️  Starting the background jobs..."
(cd apps/api && exec $VAULT_RUN api -- .venv/bin/python -m celery -A plane worker -l info --concurrency=1) >"$LOGS/celery-worker.log" 2>&1 &
(cd apps/api && exec $VAULT_RUN api -- .venv/bin/python -m celery -A plane beat -l info) >"$LOGS/celery-beat.log" 2>&1 &

# Self-hosted Telegram Bot API server (infrastructure/docker/telegram-bot-api): reaches Telegram's data centres
# directly, so the bot works where api.telegram.org is blocked. Runs when TELEGRAM_API_ID/HASH are set; localhost only.
$VAULT_RUN api -- bash -c '
  if [ -n "${TELEGRAM_API_ID:-}" ] && docker image inspect eaglelion-telegram-bot-api:local >/dev/null 2>&1; then
    echo "🛰️  Starting the Telegram Bot API server..."
    docker rm -f eagleup-telegram-bot-api >/dev/null 2>&1 || true
    docker run -d --name eagleup-telegram-bot-api \
      --restart unless-stopped -p 127.0.0.1:18081:8081 -e TELEGRAM_API_ID -e TELEGRAM_API_HASH \
      -v eagleup_telegram_bot_api:/var/lib/telegram-bot-api eaglelion-telegram-bot-api:local >/dev/null
  fi'

# the Telegram bot (mention notifications) polls Telegram for "Start" presses. Only with this project's own bot token
# (Vault api: TELEGRAM_BOT_TOKEN, empty by default): one token polled by two copies of the app makes both fail
if $VAULT_RUN api -- bash -c '[ -n "${TELEGRAM_BOT_TOKEN:-}" ]'; then
  echo "📨 Starting the Telegram bot..."
  (cd apps/api && exec $VAULT_RUN api -- .venv/bin/python manage.py telegram_bot) >"$LOGS/telegram-bot.log" 2>&1 &
else
  echo "📨 Telegram bot off: no TELEGRAM_BOT_TOKEN in Vault (api); add this copy's own bot token there to turn it on"
fi

# the live server keeps the pages editor connected (without it pages show "Connection lost")
echo "📝 Starting the live server..."
(cd apps/live && pnpm build >/dev/null && LIVE_LISTEN_HOST=127.0.0.1 exec $VAULT_RUN live -- node .) >"$LOGS/live.log" 2>&1 &

print_services
echo "📄 Logs: apps/api/logs/     🛑 Stop: Ctrl+C (the app only) or ./docs/scripts/stop.sh (everything)"
echo ""

# the web app, Super Admin and the public pages (space); their settings are the same addresses
# (on this copy's own ports: the package.json scripts name the default ones)
if [[ " $* " == *" --prod "* ]]; then
  # all three from production builds: no development server runs with --prod. A Vite development server runs code
  # sent to it in a request (the December 2026 break-in came through Super Admin's), so it must never face a network.
  # The shared packages they use first, then each app with its settings from Vault (built into the bundle).
  echo "📦 Building the web app, Super Admin and the public pages for production (a few minutes; log: apps/api/logs/web-build.log)..."
  if ! (pnpm turbo run build --filter=web^... --filter=admin^... --filter=space^... &&
    for app in web admin space; do
      (cd "apps/$app" && $VAULT_RUN "$app" -- ./node_modules/.bin/react-router build) || exit 1
    done) >"$LOGS/web-build.log" 2>&1; then
    echo "✗ The production build failed: see apps/api/logs/web-build.log (nothing else was changed)."
    kill $(jobs -p) 2>/dev/null || true
    "$PROJECT_ROOT/docs/scripts/stop.sh" --app
    exit 1
  fi
  SERVE_STATIC="$PROJECT_ROOT/docs/scripts/lib/serve-static.mjs"
  # web and Super Admin are client-side apps: their built files; Super Admin under its base path (from Vault)
  (cd apps/web && exec node "$SERVE_STATIC" build/client 13000 127.0.0.1) >"$LOGS/web.log" 2>&1 &
  (cd apps/admin && exec $VAULT_RUN admin -- sh -c \
    'exec node "$0" build/client 13001 127.0.0.1 "${VITE_ADMIN_BASE_PATH:-/}"' "$SERVE_STATIC") >"$LOGS/admin.log" 2>&1 &
  # the public pages render on the server: React Router's production server
  (cd apps/space && exec $VAULT_RUN space -- env HOST=127.0.0.1 PORT=13002 NODE_ENV=production \
    ./node_modules/.bin/react-router-serve ./build/server/index.js) >"$LOGS/space.log" 2>&1 &
  echo "🌐 Web app, Super Admin and public pages: production builds on 127.0.0.1:13000, :13001 and :13002 (rebuilt on every start)"
else
  for app in web:13000 admin:13001 space:13002; do
    # each app's own react-router, not through pnpm: three pnpm runs at once (with the live build's) race on pnpm's
    # workspace state file and fail with "Unexpected end of JSON input". Only on this PC (--host 127.0.0.1): a
    # development server runs code sent to it, so a server uses --prod.
    (cd "apps/${app%%:*}" && exec $VAULT_RUN "${app%%:*}" -- ./node_modules/.bin/react-router dev \
      --host 127.0.0.1 --port "${app#*:}" --strictPort) &
  done
fi
wait
