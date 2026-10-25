#!/usr/bin/env bash
# Set this project up on a PC. Safe to run again: whatever is already in place is left alone.
#
#   ./docs/scripts/setup.sh              install what's missing, put the settings in Vault, install the dependencies,
#                                        prepare the database; then start everything with ./docs/scripts/run.sh
#   ./docs/scripts/setup.sh --seed-demo  seed the EagleLion and Star Pay demo workspaces (run.sh must be running)
#   ./docs/scripts/setup.sh --export     pack this PC's database, uploads and settings into plane-backup/ to move them
#                                        to another PC (copy that folder into the project there, then run setup.sh)
#
# Settings live in Vault only (infrastructure/vault): on the first run the .env files are made from the templates (or
# taken from plane-backup/env/), given this install's own secrets, stored in Vault, and then moved out of the project
# into plane-backup/env/ (git-ignored; keep it private).
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"
BACKUP="$ROOT/plane-backup"
VAULT_RUN="python3 $ROOT/infrastructure/vault/scripts/vault-run.py"
COMPOSE="docker compose -f infrastructure/docker/compose/local.yml"
ENV_FILES=(infrastructure/docker/compose/.env apps/api/.env apps/web/.env apps/admin/.env apps/space/.env apps/live/.env)
export PATH="$HOME/.local/bin:$PATH"

has() { command -v "$1" >/dev/null 2>&1; }
step() { echo ""; echo "━━━ $* ━━━"; }
vault_ready() { [ -f infrastructure/vault/.secrets/init.json ]; }

# ── --export: everything another PC needs, in plane-backup/ ──────────────────────────────────────────────────────────
if [ "${1:-}" = "--export" ]; then
  mkdir -p "$BACKUP/env" && chmod 700 "$BACKUP"
  step "Database and file storage"
  python3 infrastructure/vault/scripts/start.py >/dev/null
  $VAULT_RUN --files docker-stack,api -- $COMPOSE up -d plane-db plane-minio >/dev/null
  sleep 3
  $VAULT_RUN --files docker-stack,api -- $COMPOSE exec -T plane-db pg_dump -U plane -d plane -Fc >"$BACKUP/db.dump"
  docker run --rm -v plane-custom_uploads:/data -v "$BACKUP":/backup alpine \
    sh -c "tar czf /backup/uploads.tgz -C /data . && chown $(id -u):$(id -g) /backup/uploads.tgz"
  step "Settings (written out from Vault)"
  python3 infrastructure/vault/scripts/env-from-vault.py --write --out "$BACKUP/env" >/dev/null
  chmod -R go-rwx "$BACKUP"
  echo ""
  echo "✅ $(du -sh "$BACKUP" | cut -f1) in plane-backup/. It holds secrets: copy it privately, never commit or share it."
  exit 0
fi

# ── --seed-demo: the demo workspaces, through the app's own API ──────────────────────────────────────────────────────
if [ "${1:-}" = "--seed-demo" ]; then
  # each new demo account gets a temporary password generated into Vault (secret/eaglelion/local/seed-accounts),
  # never written to disk; nothing is duplicated on a second run
  cd apps/api
  mapfile -t SETTINGS < <($VAULT_RUN api -- .venv/bin/python manage.py seed_demo_workspaces --list-accounts 2>/dev/null)
  python3 "$ROOT/infrastructure/vault/scripts/seed-accounts.py" "${SETTINGS[@]}"
  $VAULT_RUN api,seed-accounts -- .venv/bin/python manage.py seed_demo_workspaces
  exit 0
fi

if [ "$(id -u)" -eq 0 ]; then
  echo "Run this as your normal user, not with sudo (it asks for sudo itself when it installs something)."
  exit 1
fi

# ── 1. Tools: Docker, Node.js + pnpm, Python 3.12 (through uv) ───────────────────────────────────────────────────────
step "Tools"
if ! has docker; then
  echo "Installing Docker (asks for your password)..."
  # Docker's official convenience installer over HTTPS
  # nosemgrep: bash.curl.security.curl-pipe-bash.curl-pipe-bash
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
  echo "⚠️  Docker was just installed: log out and back in (so it works without sudo), then run this script again."
  exit 1
fi
if ! has node; then
  echo "Installing Node.js (asks for your password)..."
  # NodeSource's official installer over HTTPS
  # nosemgrep: bash.curl.security.curl-pipe-bash.curl-pipe-bash
  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt-get install -y nodejs
fi
if ! has pnpm; then
  # the pnpm version pinned in package.json, through corepack, installed for this user
  corepack enable --install-directory "$HOME/.local/bin" pnpm
fi
if ! has uv; then
  # Astral's official installer over HTTPS; uv brings the Python version the API needs without touching the system's
  # nosemgrep: bash.curl.security.curl-pipe-bash.curl-pipe-bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
echo "docker $(docker --version | awk '{print $3}' | tr -d ,)  node $(node --version)  pnpm $(pnpm --version)  uv $(uv --version | awk '{print $2}')"

# ── 2. Settings, in Vault ────────────────────────────────────────────────────────────────────────────────────────────
step "Settings (Vault)"
if vault_ready; then
  python3 infrastructure/vault/scripts/start.py >/dev/null
  echo "✓ Vault is set up and unsealed; settings are read from it"
else
  for target in "${ENV_FILES[@]}"; do
    saved="$BACKUP/env/$target"
    if [ -f "$target" ]; then
      continue
    elif [ -f "$saved" ]; then
      cp "$saved" "$target" && echo "✓ $target (from plane-backup)"
    else
      cp "$target.example" "$target" && echo "✓ $target (from the template)"
    fi
  done
  # the API runs on this machine, not in Docker: it reaches the containers through their published ports
  sed -i -E 's/^POSTGRES_HOST=.*/POSTGRES_HOST="localhost"/; s/^POSTGRES_PORT=.*/POSTGRES_PORT=5433/;
    s/^REDIS_HOST=.*/REDIS_HOST="localhost"/; s/^RABBITMQ_HOST=.*/RABBITMQ_HOST="localhost"/' apps/api/.env
  grep -q '^SECRET_KEY=' apps/api/.env || echo "SECRET_KEY=\"$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')\"" >>apps/api/.env
  # this install's own random passwords (the templates hold public defaults)
  python3 docs/scripts/lib/generate-secrets.py
  python3 infrastructure/vault/scripts/start.py >/dev/null 2>&1 || docker compose -f infrastructure/vault/compose.yml up -d
  python3 infrastructure/vault/scripts/setup.py
  python3 infrastructure/vault/scripts/env-to-vault.py
  # stored and verified in Vault: nothing reads the .env files any more, so they leave the project
  mkdir -p "$BACKUP/env" && chmod 700 "$BACKUP"
  for target in "${ENV_FILES[@]}"; do
    if [ -f "$target" ]; then
      mkdir -p "$BACKUP/env/$(dirname "$target")"
      mv "$target" "$BACKUP/env/$target"
    fi
  done
  chmod -R go-rwx "$BACKUP"
  echo "✓ Settings are in Vault; the .env files were moved to plane-backup/env/ (keep it private)"
fi
echo "  Vault UI: http://127.0.0.1:8200/ui (Method: Username, user admin; password in infrastructure/vault/.secrets/admin.json)"

# ── 3. Dependencies ──────────────────────────────────────────────────────────────────────────────────────────────────
step "JavaScript packages"
pnpm install

step "Python environment for the API"
[ -x apps/api/.venv/bin/python ] || uv venv --python 3.12 apps/api/.venv
uv pip install --quiet --python apps/api/.venv/bin/python -r apps/api/requirements/local.txt
echo "✓ apps/api/.venv ($(apps/api/.venv/bin/python --version))"

step "Shared packages"
pnpm turbo run build --filter="./packages/*" --output-logs=errors-only

# ── 4. Database ──────────────────────────────────────────────────────────────────────────────────────────────────────
step "Database"
$VAULT_RUN --files docker-stack,api -- $COMPOSE up -d plane-db plane-redis plane-mq plane-minio
echo -n "waiting for Postgres"
until $VAULT_RUN --files docker-stack,api -- $COMPOSE exec -T plane-db pg_isready -U plane >/dev/null 2>&1; do
  echo -n "."
  sleep 2
done
echo " ready"

tables="$($VAULT_RUN --files docker-stack,api -- $COMPOSE exec -T plane-db psql -U plane -d plane -Atc \
  "select count(*) from information_schema.tables where table_schema = 'public'" 2>/dev/null || echo 0)"
if [ "${tables//[^0-9]/}" = "0" ] && [ -f "$BACKUP/db.dump" ]; then
  echo "Restoring the database from plane-backup..."
  $VAULT_RUN --files docker-stack,api -- $COMPOSE exec -T plane-db pg_restore -U plane -d plane --no-owner <"$BACKUP/db.dump" || true
  if [ -f "$BACKUP/uploads.tgz" ]; then
    docker run --rm -v plane-custom_uploads:/data -v "$BACKUP":/backup alpine sh -c "tar xzf /backup/uploads.tgz -C /data"
  fi
fi

cd apps/api
$VAULT_RUN api -- .venv/bin/python manage.py migrate --noinput
# what the API's Docker image does at start: register this instance and load its settings, or Super Admin never loads
$VAULT_RUN api -- .venv/bin/python manage.py register_instance "$(cat /etc/machine-id 2>/dev/null || hostname | sha256sum | cut -c1-64)"
$VAULT_RUN api -- .venv/bin/python manage.py configure_instance >/dev/null
cd "$ROOT"

echo ""
echo "✅ All set. Start everything with:  ./docs/scripts/run.sh"
echo "   A new database needs its instance admin: open http://localhost:3001/super-admin/ once it runs."
