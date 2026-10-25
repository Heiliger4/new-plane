#!/usr/bin/env bash
# The web, admin, space and live images each read their own Dockerfile.dockerignore (Docker only reads the one next
# to the Dockerfile, and won't follow a link). They must stay identical, or one image could pick up files the others
# leave out (like .env files or keys). Exits 1 and names the copies that differ.
set -euo pipefail
cd "$(dirname "$0")/../../.."
reference=infrastructure/docker/web/Dockerfile.dockerignore
status=0
for app in admin space live; do
  if ! cmp -s "$reference" "infrastructure/docker/$app/Dockerfile.dockerignore"; then
    echo "infrastructure/docker/$app/Dockerfile.dockerignore differs from $reference"
    status=1
  fi
done
[ "$status" -eq 0 ] && echo "The four Dockerfile.dockerignore copies are identical."
exit "$status"
