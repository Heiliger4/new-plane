# Vault

HashiCorp Vault keeps Eaglelion's settings and secrets encrypted, versioned and audited, in one place. The apps start
with their settings straight from Vault, so no `.env` file with secrets has to be on disk.

```
infrastructure/vault/
├── compose.yml        this copy's own Vault server (eagleup-vault; hashicorp/vault, pinned), on 127.0.0.1:18200 only
├── config/vault.hcl   server settings: integrated Raft storage on a Docker volume, web UI on
├── policies/          admin.hcl (the admin login), eaglelion-read.hcl (apps and CI: read Eaglelion's settings only)
├── scripts/           setup.py, start.py, vault-run.py, env-to-vault.py, env-from-vault.py, copy-env.py (fill this Vault
│                      from another one, read-only there, ports moved) (Python 3, standard library)
└── .secrets/          unseal keys, admin login, read-only app login: git-ignored, readable by you only. Never share it.
                       shared-vault-8200/: the login of the older copy's Vault (port 8200), used by copy-env.py only
```

## Use it

```bash
python3 infrastructure/vault/scripts/start.py          # start and unseal (docs/scripts/run.sh does this too)
python3 infrastructure/vault/scripts/setup.py          # first time only: initialise, unseal, configure, admin login
python3 infrastructure/vault/scripts/env-to-vault.py   # store the .env files in Vault (and verify them)
python3 infrastructure/vault/scripts/env-from-vault.py # compare .env files with Vault; --write [--out DIR] to write them
```

## How the apps get their settings

`docs/scripts/run.sh` starts every part through `scripts/vault-run.py`:

```bash
python3 infrastructure/vault/scripts/vault-run.py api -- .venv/bin/python manage.py runserver
python3 infrastructure/vault/scripts/vault-run.py --files docker-stack,api -- docker compose -f infrastructure/docker/compose/local.yml up -d
```

- It signs in as `eaglelion-app` (policy `eaglelion-read`: read `secret/eaglelion/*`, nothing else; 5-minute tokens),
  reads the component's settings, revokes its token, and starts the program with them as environment variables only.
- Docker Compose needs files for `env_file`: with `--files` each component is written to a private temporary file in
  memory (`/run/user/<you>`, mode 600), passed to Compose as `EAGLELION_<COMPONENT>_ENV_FILE`, and deleted when the
  command ends. Without those variables the compose files read the usual `.env` files.
- Once Vault is set up, settings come from Vault only: nothing falls back to a `.env` file. Only before that (no
  `.secrets/`, e.g. a fresh clone) does it use the `.env` files; `docs/scripts/setup.sh` makes them, stores them in
  Vault and then moves them out of the project.
- Backend tests use the example settings, not Vault: `EAGLELION_API_ENV_FILE=$PWD/apps/api/.env.example docker compose -f infrastructure/docker/compose/test.yml ...`

Web UI: http://127.0.0.1:18200/ui. Choose **Method: Username**, user `admin`; the password is in
`infrastructure/vault/.secrets/admin.json`.

## Where the settings are

One secret per `.env` file, under `secret/eaglelion/<environment>/` (environment `local` here):

| Secret                                | File                                 |
| ------------------------------------- | ------------------------------------ |
| `secret/eaglelion/local/docker-stack` | `infrastructure/docker/compose/.env` |
| `secret/eaglelion/local/api`          | `apps/api/.env`                      |
| `secret/eaglelion/local/web`          | `apps/web/.env`                      |
| `secret/eaglelion/local/admin`        | `apps/admin/.env`                    |
| `secret/eaglelion/local/space`        | `apps/space/.env`                    |
| `secret/eaglelion/local/live`         | `apps/live/.env`                     |

Vault holds the app's settings only. The seed accounts' passwords are not in Vault: they're in `seed/credentials.md`
on the machine that ran the seeds (see `seed/README.md`). An older `secret/eaglelion/local/seed-accounts` secret from
before that is no longer read by anything; delete it in the UI whenever you like.

Vault keeps every version of each secret: an edit can be compared and rolled back in the UI. Change a setting in
Vault, then restart the app (or `run.sh`) to pick it up.

## How it is secured

- **Sealed at rest**: everything is encrypted on disk; after a restart Vault is sealed until 3 of its 5 unseal keys
  are given (`start.py` uses the saved ones).
- **No root token in use**: it was revoked after setup. The `admin` login has the `admin` policy, with 8-hour
  sessions. Make a new root token only for emergencies, with the unseal keys (`vault operator generate-root`).
- **Audit log**: every request is recorded in `/vault/logs/audit.log` (the `eaglelion-vault_logs` volume), with secret
  values hashed.
- **Local only**: the API and UI listen on 127.0.0.1 over plain HTTP. A shared or production Vault needs TLS, auto-unseal
  with a cloud KMS instead of saved keys, unseal keys held by different people, and sign-in through your identity
  provider (OIDC) or AppRole for apps and CI, with the `eaglelion-read` policy.
