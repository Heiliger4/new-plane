# Jenkins

Eaglelion's CI. Every new commit on `main` runs `Jenkinsfile`: secrets (Gitleaks), code scanning (Semgrep),
dependency and Dockerfile vulnerabilities (Trivy, pnpm audit, pip-audit), Python SAST (Bandit), the API lint (Ruff),
web formatting, lint, types and translations, the API image (Trivy) and the whole backend test suite with a coverage
floor (raise it when coverage goes up, never lower it). The build fails on any finding; each stage runs even when an
earlier one failed, so one build shows every problem.

```
infrastructure/jenkins/
├── compose.yml      Jenkins and its private Docker daemon (Docker-in-Docker), UI on 127.0.0.1:8080 only
├── Dockerfile       the Jenkins LTS image plus the Docker command line (pinned)
├── plugins.txt      the plugins, pinned
├── casc/            the whole configuration as code: admin login, security, the "eaglelion" pipeline job
├── Jenkinsfile      the pipeline
└── scripts/start.py start it (fetches the admin password from Vault)
```

## Use it

```bash
python3 infrastructure/jenkins/scripts/start.py   # start (and wait until it's up)
./docs/scripts/stop.sh                        # stops it along with everything else
```

Open http://127.0.0.1:8080, user `admin`. The password is in Vault: in the Vault UI, `secret/` →
`eaglelion/local/jenkins`. The first start creates it there; it is never written to a file.

Jenkins isn't started by `run.sh`: the builds need most of this machine's memory, so start it when you want CI to
run. It checks for new commits every 2 minutes, and **Build Now** on the `eaglelion` job runs it at once.

## How it works

- **Source**: the job clones this project from its git data, mounted read-only (`.git` only, never the working
  folder, which holds Vault's keys). It builds `main` as committed locally, pushed or not.
- **Isolation**: every check runs in its own throwaway container (pinned images) on a private Docker daemon, not this
  machine's Docker, so a build can't reach the dev stack, Vault or their data. The daemon is reachable only from
  Jenkins, over TLS, on a private network.
- **Security**: one admin login, no sign-up, nothing visible without signing in, no inbound agents, configuration
  only from `casc/` (applied at every start).
- **Reports**: the Semgrep report (SARIF) and the software bill of materials (CycloneDX) are kept with each build.
- **Exceptions**: an accepted vulnerability goes in `security/config/trivyignore.yaml` with a reason and an expiry
  date; a Semgrep finding that is safe after review gets a `nosemgrep: <rule>` comment with the reason above it.
