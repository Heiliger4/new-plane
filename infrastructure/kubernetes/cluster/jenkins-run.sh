#!/usr/bin/env bash
# Start a pipeline run by hand, with parameters (laptop cluster).
#   infrastructure/kubernetes/cluster/jenkins-run.sh qa   "SERVICE_TARGET=all&RUN_TESTS=true&UPDATE_ARGOCD=true"
#   infrastructure/kubernetes/cluster/jenkins-run.sh main "SERVICE_TARGET=all"
#   infrastructure/kubernetes/cluster/jenkins-run.sh qa status        # last run: number, result, still running?
#   infrastructure/kubernetes/cluster/jenkins-run.sh qa log           # last run's log (colour codes removed)
#   infrastructure/kubernetes/cluster/jenkins-run.sh main approve     # click "Release to production" on the waiting run
set -euo pipefail
BRANCH=$1; WHAT=${2:-}
J=http://jenkins.eagleup.localhost
P=$(kubectl -n jenkins get secret jenkins-admin -o jsonpath='{.data.password}' | base64 -d)
JAR=$(mktemp); trap 'rm -f "$JAR"' EXIT
crumb() { curl -s -u "admin:$P" -c "$JAR" "$J/crumbIssuer/api/json" | python3 -c "import sys,json;print(json.load(sys.stdin)['crumb'])"; }
case "$WHAT" in
  status) curl -s -u "admin:$P" "$J/job/eagleup/job/$BRANCH/lastBuild/api/json?tree=number,result,building"; echo ;;
  log)    curl -s -u "admin:$P" "$J/job/eagleup/job/$BRANCH/lastBuild/consoleText" | sed 's/\x1b\[[0-9;]*m//g' ;;
  approve)
    C=$(crumb)
    curl -s -o /dev/null -w "approve %{http_code}\n" -u "admin:$P" -b "$JAR" -H "Jenkins-Crumb: $C" -X POST \
      "$J/job/eagleup/job/$BRANCH/lastBuild/input/Release/proceedEmpty" ;;
  *)
    C=$(crumb)
    curl -s -o /dev/null -w "start %{http_code}\n" -u "admin:$P" -b "$JAR" -H "Jenkins-Crumb: $C" -X POST \
      "$J/job/eagleup/job/$BRANCH/buildWithParameters?${WHAT:-SERVICE_TARGET=changed}" ;;
esac
