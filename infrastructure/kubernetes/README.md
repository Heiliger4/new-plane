# Kubernetes (reserved)

Kubernetes manifests or Helm charts for running Eaglelion on a cluster. One folder per environment
(e.g. `staging/`, `production/`); images come from `apps/*/Dockerfile.*` and `infrastructure/docker/`.
Secrets come from the cluster's secret store, never from files in this repository.
