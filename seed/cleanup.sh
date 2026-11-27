#!/usr/bin/env bash
# Remove the demo and sample data the seeds added, so the database is ready for production (see seed/README.md).
# Only what a seed provably made goes, every seed account included, with seed/credentials.md; anything with real
# work in it is kept and listed. Vault is only read (the app's database and storage settings), never changed.
#
#   seed/cleanup.sh                          list what would be removed (changes nothing)
#   seed/cleanup.sh --delete                 remove it, after typing "delete" to confirm
#   seed/cleanup.sh --delete --no-input      remove it without asking
#   seed/cleanup.sh --only starter,activity  only these: workspaces, starter, scenarios, activity, deadlines, pictures, accounts
#
# Back up first (./docs/scripts/setup.sh --export): the rows are deleted for good.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VAULT_RUN="python3 $ROOT/infrastructure/vault/scripts/vault-run.py"
# the seed app lives at the repo root, outside the API: both have to be importable
export PYTHONPATH="$ROOT:$ROOT/apps/api${PYTHONPATH:+:$PYTHONPATH}"

case "${1:-}" in
  help | -h | --help)
    sed -n '2,11p' "$ROOT/seed/cleanup.sh" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac
if [ ! -x "$ROOT/apps/api/.venv/bin/python" ]; then
  echo "This PC isn't set up yet: run ./docs/scripts/setup.sh first."
  exit 1
fi
cd "$ROOT/apps/api"
exec $VAULT_RUN api -- .venv/bin/python manage.py seed_cleanup "$@"
