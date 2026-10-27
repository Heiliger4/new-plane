#!/bin/sh
# Connects this pod to Jenkins as an agent. The Kubernetes plugin passes JENKINS_URL, JENKINS_SECRET and
# JENKINS_AGENT_NAME; the agent program is downloaded from the controller itself, so it always matches its version.
set -eu
curl -fsSL --retry 10 --retry-delay 3 --retry-all-errors -o /tmp/agent.jar "${JENKINS_URL%/}/jnlpJars/agent.jar"
exec java ${JAVA_OPTS:-} -jar /tmp/agent.jar \
  -url "$JENKINS_URL" -secret "$JENKINS_SECRET" -name "$JENKINS_AGENT_NAME" \
  -workDir "${JENKINS_AGENT_WORKDIR:-/home/jenkins/agent}" -webSocket
