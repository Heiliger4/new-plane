# The Jenkins controller that runs in the cluster (chart jenkins/jenkins, platform/values/jenkins.yaml): the LTS
# image the chart expects, with every plugin baked in at a fixed version (plugins.txt), so starting Jenkins never
# downloads anything and two starts always run the same plugins. Build and push (tag in platform/values/jenkins.yaml):
#   docker build -t docker.io/santos44/eagleup:jenkins-controller-2.580.1-1 infrastructure/jenkins/controller
ARG BASE=jenkins/jenkins:2.580.1-lts-jdk21@sha256:a660310e39ade10631f774bacd5219de767dfd08947ea5c32a739b5e5bb382c1
FROM ${BASE}
COPY --chown=jenkins:jenkins plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
# the official image already runs as "jenkins"; said again so it can't change silently
USER jenkins
ARG REVISION=unknown
LABEL org.opencontainers.image.title="eagleup-jenkins-controller" \
      org.opencontainers.image.source="https://gitlab.com/pauloskidus48/eagleup" \
      org.opencontainers.image.revision="$REVISION"
