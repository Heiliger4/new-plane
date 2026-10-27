# The build agent: every pipeline run gets a fresh pod with this image (infrastructure/jenkins/agent-pod.yaml).
# Java to talk to Jenkins, git, the Docker command line (with Compose and Buildx) to use the builder, and kubectl to
# render and check the Kubernetes manifests (it has no cluster credentials: it never talks to the cluster).
#   docker build -t docker.io/santos44/eagleup:jenkins-agent-2.580.1-1 infrastructure/jenkins/agent
ARG BASE=jenkins/jenkins:2.580.1-lts-jdk21@sha256:a660310e39ade10631f774bacd5219de767dfd08947ea5c32a739b5e5bb382c1
FROM ${BASE}
USER root
# the Docker command line, unless the base already has it (the local build reuses the existing Jenkins image)
RUN if ! command -v docker >/dev/null; then \
      apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
      && install -m 0755 -d /etc/apt/keyrings \
      && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
      && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
        > /etc/apt/sources.list.d/docker.list \
      && apt-get update && apt-get install -y --no-install-recommends docker-ce-cli docker-buildx-plugin docker-compose-plugin \
      && rm -rf /var/lib/apt/lists/*; \
    fi
ARG KUBECTL_VERSION=v1.36.1
RUN curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
  && echo "$(curl -fsSL "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256")  /usr/local/bin/kubectl" | sha256sum -c - \
  && chmod 0755 /usr/local/bin/kubectl
COPY agent-entrypoint.sh /usr/local/bin/agent-entrypoint.sh
USER jenkins
WORKDIR /home/jenkins/agent
ENTRYPOINT ["/usr/local/bin/agent-entrypoint.sh"]
ARG REVISION=unknown
LABEL org.opencontainers.image.title="eagleup-jenkins-agent" \
      org.opencontainers.image.source="https://gitlab.com/pauloskidus48/eagleup" \
      org.opencontainers.image.revision="$REVISION"
