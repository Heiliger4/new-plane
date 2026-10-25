# 5. Security Notes

How people sign in, what they may do, how secrets are kept, and what data goes where. The detailed audit and
checklist are in [`security/audits/`](../../security/audits); reporting a vulnerability: `.github/SECURITY.md`.

## 5.1 Authentication

| Mechanism                  | Details                                                                                                                                                                                                                                                           |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Password sign-in           | Passwords must score at least 3 of 4 on zxcvbn (Django's validators too); stored with Django's password hashing. Accounts an admin creates must change their password at first sign-in (forced-password-change middleware).                                       |
| One-time code / magic code | Codes by email, short-lived.                                                                                                                                                                                                                                      |
| Password reset             | By emailed code or link; on reset every signed-in device is signed out and the person is told by email.                                                                                                                                                           |
| OAuth                      | Google, GitHub, GitLab, Gitea; each switched on in Super Admin. OAuth tokens are stored encrypted.                                                                                                                                                                |
| Two-factor (TOTP)          | Authenticator app, required per workspace member (one by one or in bulk) or per workspace. The secret is stored encrypted; a code can't be used twice; recovery codes are stored as hashes and work once. Until confirmed, only account and 2FA endpoints answer. |
| Sessions                   | Server-side, in PostgreSQL. HTTP-only cookie, `Secure` on HTTPS, `SameSite=Lax`, **8 hours** (`SESSION_COOKIE_AGE`).                                                                                                                                              |
| Super Admin                | Separate cookie (`admin-session-id`), **15 minutes** (`ADMIN_SESSION_COOKIE_AGE`); every sign-in, change and expiry is recorded in the activity log.                                                                                                              |
| API keys (`/api/v1/`)      | `X-API-Key` header, per-key rate limit (`API_KEY_RATE_LIMIT`). A key is shown once when it is created; the database keeps only its SHA-256 hash (`sha256:...`), and each request's key is hashed and compared.                                                    |
| Rate limits                | Anonymous requests 30/minute; sign-in attempts `AUTHENTICATION_RATE_LIMIT`; API keys `API_KEY_RATE_LIMIT`.                                                                                                                                                        |

## 5.2 Authorization

- **Workspace roles:** Admin (20), Member (15), Guest (5), plus named roles (C-Suite on the Admin base, Director on the
  Member base) and custom roles built from **11 feature permissions** (`utils/permissions/registry.py`): view all KPI
  scores, recalculate KPIs, manage KPI templates, rate team leads, assign directors, manage the spotlight, manage
  roles, view the executive dashboard, use the assistant, view analytics, view the activity log.
- **Project roles:** Admin, Member, Guest. A workspace admin is always admin in every project (enforced on save and
  by migration 0150). A workspace member can be made project admin by a workspace admin. A workspace guest is always
  a project guest.
- **Teamspaces:** switches per teamspace (create work items, move work items, decide intake requests).
- **Estimates:** only workspace admins change the estimate scale; only admins and leads (project admins, project and
  teamspace leads) set a work item's estimate, and it locks once work starts.
- **Project admins only** (workspace admins are admins in every project): archiving and restoring a project,
  publishing it to the web and changing or stopping its public page, workflow states, member roles, project
  invitations.
- Every rule is enforced in the API; the frontend only hides what a person can't use.

**Published projects (public pages, `apps/space`).** A project admin can publish a project to a public link (the
"anchor"). What it allows:

| Who                                   | Can                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Anyone with the link** (no sign-in) | See the project's work items (name, description, state, priority, labels, dates, assignees' names), its labels, sprints, modules, and the comments, reactions and votes; in the layouts the admin allowed (list, board, calendar, timeline, spreadsheet). Intake requests appear only once decided (accepted, declined or duplicate), never while pending or snoozed. |
| **Signed-in people** (any account)    | Comment, react and vote, but only when the admin switched each one on; edit or delete only their own comments and reactions; file a request into the intake the admin published with the page (and edit their own).                                                                                                                                                   |
| **Project members**                   | See whether the project is published and its settings.                                                                                                                                                                                                                                                                                                                |
| **Project admins**                    | Publish, change the settings (layouts, comments, reactions, votes, intake) and stop publishing.                                                                                                                                                                                                                                                                       |

Nobody on a public page can change work items, see other projects, pages, members' emails or private files.
Publishing is for sharing a roadmap or collecting feedback with people outside the workspace; for confidential
projects, don't publish (anyone who gets the link can read it).

## 5.3 Secrets handling

- **HashiCorp Vault is the only store of settings and secrets** (`infrastructure/vault`). Apps start through
  `vault-run.py`, which signs in with a read-only login (`eaglelion-read` policy, 5-minute tokens), hands the
  settings to the program as environment variables and revokes its token. No `.env` file with secrets is on disk.
- Vault is encrypted at rest, sealed after every restart (3 of 5 unseal keys), keeps every version of every secret,
  writes an audit log with values hashed, and has no root token in use.
- **Encryption at rest:** sensitive columns (OAuth tokens, response-encryption keys, 2FA secrets, Super Admin secrets
  such as SMTP passwords and API keys) are encrypted with AES-256-GCM under a key ring (`DATA_ENCRYPTION_KEYS`).
  Keys rotate with `manage.py rotate_data_encryption`.
- **Super Admin never shows stored secrets:** the settings page gets a placeholder for each secret that is set; saving
  the placeholder keeps it, typing a new value replaces it. Webhook signing secrets are shown only when created or
  regenerated.
- **Encrypted API responses (optional):** clients send `X-Encrypt-Response: true` and get AES-256-GCM-encrypted JSON
  under a per-person key, never sent in a request (`security/guides/api-response-encryption.md`).
- **Secret scanning:** gitleaks on every commit (pre-commit hook) and over the whole history in CI.
- **Rules:** never put secrets in code, files, logs, URLs or request headers; generate new random secrets per
  environment (`docs/scripts/lib/generate-secrets.py`); never reuse local secrets in production.

## 5.4 Data privacy

**What leaves the servers.** Nothing by default. Plane's telemetry, PostHog analytics, the GitHub version check,
Microsoft Clarity session recording and every outside image, font and link in the emails were removed. The public
instance endpoint only says whether the instance is set up. Outside services are used only when an admin turns
them on:

| Feature           | Sends                                             | To                                |
| ----------------- | ------------------------------------------------- | --------------------------------- |
| Email             | The email (to the recipient's mail server)        | Your SMTP server                  |
| Griffin assistant | Questions and the workspace data needed to answer | Google Gemini (`GEMINI_API_KEY`)  |
| Telegram bot      | Notifications with work item details              | Telegram                          |
| AI writing helper | Text people choose to send                        | OpenAI (key in Super Admin)       |
| Unsplash images   | Search words                                      | Unsplash (key in Super Admin)     |
| Webhooks          | Event data                                        | URLs a workspace admin configures |
| OAuth sign-in     | The sign-in exchange                              | Google / GitHub / GitLab / Gitea  |
| KPI data sources  | Member identifiers for the period                 | The configured providers          |

For confidential work, decide deliberately about Griffin and Telegram: real work data goes to those companies.

**Retention.** Workspace activity log: 6 months, trimmed nightly. API logs, email-notification logs, webhook logs,
page versions, work item description versions and old export links are cleaned up nightly. Soft-deleted data is
removed for good after `HARD_DELETE_AFTER_DAYS`.

**Access to data.** Files are private: uploads and downloads use short-lived signed URLs; exports are private to
the person who asked. Saved views are private. Published (space) pages exist only for projects an admin chooses to
publish, and anyone with their link can read them (see 5.2). The starter project a new workspace gets loads
nothing from outside servers.

## 5.5 Protection in transit and in the browser

- HTTPS in production through the Caddy proxy; HSTS (1 year), `SECURE_SSL_REDIRECT`.
- Security headers on every response: Content-Security-Policy (HTML and API), `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cross-Origin-Opener-Policy: same-origin`,
  Permissions-Policy. The web image serves a CSP with the hashes of its inline scripts.
- Cookie-authenticated writes must come from the app's own origins (origin check) and carry a CSRF token.
- Request bodies are size-limited; uploads are limited by `FILE_SIZE_LIMIT`.
- In development every service listens on `127.0.0.1` only.

## 5.6 Checks that keep it secure

Jenkins runs on every commit on `main`, and the build fails on any finding: Gitleaks, Semgrep, Trivy (files,
Dockerfiles and the API image), pnpm audit, pip-audit, Bandit, Ruff, and the whole backend test suite with a
coverage floor, which includes the security regression tests (among them a sweep that calls every workspace route
as someone from another workspace, and every project route as a colleague outside the project). Accepted
findings need a reason and an expiry (`security/config/trivyignore.yaml`) or a reviewed `nosemgrep` comment. Never
turn a scanner off or suppress a finding just to pass.

## 5.7 Open points

- The development API runs with `DEBUG=1`; never expose it (the ngrok tunnel is for testing only).
- Vault is local-only; production needs TLS, auto-unseal with a KMS, unseal keys held by different people, and OIDC
  or AppRole sign-in.
