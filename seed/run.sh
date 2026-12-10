#!/usr/bin/env bash
# Fill a development database with demo and sample data (see seed/README.md). The app must be set up
# (./docs/scripts/setup.sh) and running (./docs/scripts/run.sh); settings come from Vault, as for the app itself.
#
#   seed/run.sh demo                       the EagleLion and Star Pay demo workspaces
#   seed/run.sh eaglelion [args]           the EagleLion dataset (seed_eaglelion)
#   seed/run.sh scenarios --project X      sample work for one project (seed_project_scenarios; --clear removes it)
#   seed/run.sh activity --workspace SLUG  sample activity log entries (seed_activity_log; --clear removes them)
#   seed/run.sh deadlines --workspace SLUG sample missed-deadline cases (seed_deadlines; --clear removes them)
#   seed/run.sh pictures [--all]           profile pictures for people without one (seed_profile_pictures)
#   seed/run.sh qa --project CBESA         QA test cases and runs from seed/data/qa (seed_qa; --clear removes them)
#   seed/run.sh work_item_defects --project CBESA [--item 117]   five defects raised from one work item
#   seed/run.sh dummy                      random demo data, asked for interactively (create_dummy_data)
#   seed/run.sh workspace SLUG             a workspace's starter project, which new workspaces get by themselves
#   seed/run.sh all                        every seed above but dummy (cleanup can't tell it from real data)
#   seed/run.sh help                       this text
#
# To remove the seed data again before going to production: seed/cleanup.sh (lists it; --delete removes it).
# Neither writes to Vault (it only reads the app's settings from it): the seed accounts' sign-in details are in
# seed/credentials.md, on this machine only, and seed/cleanup.sh --delete removes them with the accounts.
#
# Anything after the subcommand is passed on to the command.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VAULT_RUN="python3 $ROOT/infrastructure/vault/scripts/vault-run.py"
# the seed app lives at the repo root, outside the API: both have to be importable
export PYTHONPATH="$ROOT:$ROOT/apps/api${PYTHONPATH:+:$PYTHONPATH}"

manage() { $VAULT_RUN api -- .venv/bin/python manage.py "$@"; }

# the demo accounts' passwords go to seed/credentials.md (local only), never to Vault
demo() { manage seed_demo_workspaces "$@"; }

# the starter project for an existing workspace (workspace_seed, the task a new workspace runs when it is created)
workspace() {
  if [ -z "${1:-}" ]; then
    echo "Which workspace? seed/run.sh workspace SLUG" >&2
    exit 1
  fi
  SEED_WORKSPACE="$1" manage shell -c '
import os
from plane.db.models import User, Workspace
from seed.tasks.workspace_seed import workspace_seed

workspace = Workspace.objects.filter(slug=os.environ["SEED_WORKSPACE"]).first()
if workspace is None:
    raise SystemExit("No workspace " + os.environ["SEED_WORKSPACE"])
if User.objects.filter(username=f"bot_user_{workspace.id}").exists():
    raise SystemExit(workspace.slug + " already has its starter project")
workspace_seed(workspace.id)
print("Starter project added to " + workspace.slug)
'
}

usage() { sed -n '2,19p' "$ROOT/seed/run.sh" | sed 's/^# \{0,1\}//'; }

command="${1:-help}"
[ $# -gt 0 ] && shift
if [ "$command" != help ] && [ ! -x "$ROOT/apps/api/.venv/bin/python" ]; then
  echo "This PC isn't set up yet: run ./docs/scripts/setup.sh first."
  exit 1
fi
cd "$ROOT/apps/api"

case "$command" in
  demo) demo "$@" ;;
  eaglelion) manage seed_eaglelion "$@" ;;
  scenarios) manage seed_project_scenarios "$@" ;;
  activity) manage seed_activity_log "$@" ;;
  deadlines) manage seed_deadlines "$@" ;;
  pictures) manage seed_profile_pictures "$@" ;;
  qa) manage seed_qa "$@" ;;
  work_item_defects) manage seed_work_item_defects "$@" ;;
  dummy) manage create_dummy_data "$@" ;;
  workspace) workspace "$@" ;;
  all)
    # every dataset: the people, workspaces and projects, their work and performance data, sample scenarios,
    # activity log entries and profile pictures (rerunning it adds nothing twice)
    demo
    manage seed_eaglelion "$@"
    manage seed_project_scenarios --project NFLX --workspace eaglelion-system-technology
    for workspace in eaglelion-system-technology eaglelion-tech star-pay; do
      manage seed_activity_log --workspace "$workspace"
    done
    manage seed_profile_pictures
    ;;
  help | -h | --help) usage ;;
  *)
    echo "Unknown seed: $command" >&2
    usage >&2
    exit 1
    ;;
esac
