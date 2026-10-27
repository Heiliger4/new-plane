#!/usr/bin/env bash
# Every service of both copies of the app on this PC (eagleup and plane-custom), numbered, with logins and status.
#   ./docs/scripts/services.sh [both|eagleup|plane-custom] [--no-secrets]
exec python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/services.py" "$@"
