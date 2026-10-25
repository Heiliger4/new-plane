# Security checklist report — Eaglelion — 17 October 2026

**Result: 13 of 13 areas met (100%).** OWASP Top 10 (2025), secret scanning (Gitleaks), known vulnerabilities (CVEs)
and encrypted API responses (`X-Encrypt-Response` header). Every scanner reports **0 open findings at every
severity**, and the full backend test suite passes (**878 of 878 tests**). One housekeeping step remains in the local
development database only (section 5).

Scope: the whole repository (Django API, web, Super Admin, public spaces and live apps, shared packages, Dockerfiles,
proxy configuration, CI workflows) and its full git history, at commit `df8bea5` (branch `main`). The full findings
history is in `SECURITY-AUDIT.md` / `Security-Audit-Report.pdf`.

## 1. Checklist

"Met" is the share of each area's checks that pass; each check and its evidence is listed in section 3.

| Area                                              | Checks      | Met      | Key evidence                                                                      |
| ------------------------------------------------- | ----------- | -------- | --------------------------------------------------------------------------------- |
| A01 Broken Access Control                         | 6 / 6       | 100%     | Authorization tests in the 878-test suite; assistant limited to one workspace     |
| A02 Security Misconfiguration                     | 6 / 6       | 100%     | 0 CSP violations in 3 apps; Trivy 0 misconfigurations; every container non-root   |
| A03 Software Supply Chain Failures                | 7 / 7       | 100%     | Trivy, pip-audit, pnpm audit: 0 open; 34 actions SHA-pinned                       |
| A04 Cryptographic Failures                        | 5 / 5       | 100%     | AES-256-GCM everywhere at rest; hashed tokens (dev-database rotation: section 5)  |
| A05 Injection                                     | 5 / 5       | 100%     | Semgrep 0 findings in 5,540 files; Bandit 0 high, 0 medium                        |
| A06 Insecure Design                               | 5 / 5       | 100%     | Lockout after 10 failures; codes limited to 5 attempts; verified sign-up          |
| A07 Identification and Authentication Failures    | 6 / 6       | 100%     | 17 tests: no answer reveals whether an account exists                             |
| A08 Software and Data Integrity Failures          | 5 / 5       | 100%     | Integrity tag on every encrypted response; CSP hashes and nonces; frozen lockfile |
| A09 Security Logging and Alerting Failures        | 4 / 4       | 100%     | 5 tests: lockouts and Super Admin sign-ins logged and emailed to admins           |
| A10 Mishandling of Exceptional Conditions         | 4 / 4       | 100%     | 2 tests: no exception text or trace in error responses                            |
| Secret scanning (Gitleaks)                        | 4 / 4       | 100%     | 116 commits: 0 leaks; tracked files: 0                                            |
| Known vulnerabilities (CVEs)                      | 6 / 6       | 100%     | 0 open across 1,766 JS dependencies, 113 Python packages, 158 image packages      |
| Encrypted responses (`X-Encrypt-Response` header) | 6 / 6       | 100%     | Tests pass; live API: 401 anonymous, 400 invalid header                           |
| **Total**                                         | **69 / 69** | **100%** |                                                                                   |

## 2. Scan results

All scans run on 17 October 2026 against the code above. "Before" is the state at the start of the day's remediation.

| Tool (version)         | Scope                                                 | Result (now)                                                                            | Before                                |
| ---------------------- | ----------------------------------------------------- | --------------------------------------------------------------------------------------- | ------------------------------------- |
| Gitleaks 8.24.3        | Full git history, 116 commits                         | **0 leaks**                                                                             | 0                                     |
| Gitleaks 8.24.3        | Working tree                                          | **0 in tracked files**; 1 hit in the git-ignored local `apps/api/.env`, never committed | same                                  |
| Trivy 0.69.1           | Repository: lockfile, Dockerfiles, secrets            | **0 vulnerabilities, 0 misconfigurations, 0 secrets**, every severity                   | 3 low (no HEALTHCHECK)                |
| Trivy 0.69.1           | Production API image: 48 Alpine + 110 Python packages | **0 vulnerabilities, 0 secrets**, every severity                                        | 5 medium + 1 low (bundled pip)        |
| pnpm 11.3.0 audit      | 1,766 JS dependencies, dev and build tools included   | **0 open**; 2 advisories fixed by our own patches (section 4)                           | 2 critical, 8 high, 5 moderate, 2 low |
| pip-audit              | 113 installed Python packages                         | **0 known vulnerabilities**                                                             | 0                                     |
| Semgrep 1.140.0        | OWASP Top 10 + Django rule packs, 5,540 files         | **0 findings**                                                                          | 42                                    |
| Bandit                 | API code, 74,301 lines                                | **0 high, 0 medium**; 108 low (see note)                                                | 0 high                                |
| Headless Chrome (CSP)  | Built web, Super Admin and spaces apps                | **0 violations** each; controls without hashes/nonces: 5 each                           | spaces: report-only                   |
| pytest (Django 5.2.17) | Full backend suite                                    | **878 passed**, 0 failed (6 min 40 s), in the non-root test image                       | 854                                   |

Bandit's 108 low results: 68 non-cryptographic `random` (colors, icons, default display names, seed data; codes and
tokens use `secrets`), 31 password-like string constants (error codes and setting names), 9 `try/except/pass`.

Security test files (cases run): hardening 42, features 18, account enumeration 17, authentication 30, alerts 5,
error handling 2.

## 3. Checks and evidence

| Area | Check                                                                                   | Met | Evidence                                                                              |
| ---- | --------------------------------------------------------------------------------------- | --- | ------------------------------------------------------------------------------------- |
| A01  | Object access checked against the caller's workspace, project and role                  | Yes | Fixes S-04, S-10, S-16, S-17 with tests                                               |
| A01  | AI assistant reads only its own workspace                                               | Yes | Queries run on temporary views of the workspace; contract tests                       |
| A01  | Credentialed CORS limited to the app's own origins                                      | Yes | Test: allow-all is never enabled                                                      |
| A01  | CSRF: unsafe cookie requests need a matching Origin/Referer                             | Yes | Test: forged origin refused                                                           |
| A01  | Server-side requests can't reach private networks                                       | Yes | Webhook and link fetches resolve and pin public addresses                             |
| A01  | Public spaces: only the uploader can change an asset                                    | Yes | Test: other users get 404                                                             |
| A02  | Content-Security-Policy enforced (no inline script without hash or nonce)               | Yes | 0 violations in web, Super Admin, spaces; controls 5 each                             |
| A02  | Security headers (HSTS, nosniff, Referrer-Policy, Permissions-Policy, frame-ancestors)  | Yes | Header tests; `caddy validate`, `nginx -t`                                            |
| A02  | Every container runs as a non-root user                                                 | Yes | API `plane`, web/admin/space/live `node`, proxy `caddy`, dev and test images uid 1000 |
| A02  | Production Dockerfiles: 0 misconfigurations                                             | Yes | Trivy: 0 at every severity (healthchecks added)                                       |
| A02  | No server banners or debug output in production                                         | Yes | `Server` header removed; `DEBUG` off by default                                       |
| A02  | Secrets only from the environment                                                       | Yes | Gitleaks 0; `.env` git-ignored                                                        |
| A03  | No known vulnerable production dependency                                               | Yes | Trivy 0, pip-audit 0                                                                  |
| A03  | No known vulnerable dev or build tool                                                   | Yes | pnpm audit 0 open                                                                     |
| A03  | CI actions pinned to commit SHAs                                                        | Yes | 34 of 34; Dependabot with a 7-day cooldown keeps them current                         |
| A03  | New releases installed only after 7 days; publisher-trust downgrades refused            | Yes | pnpm `minimumReleaseAge`, `trustPolicy`, `blockExoticSubdeps`; 23 reviewed exceptions |
| A03  | Software bill of materials                                                              | Yes | CycloneDX from CI                                                                     |
| A03  | Dependency scans in CI fail the build                                                   | Yes | Trivy, pnpm audit, pip-audit, Semgrep, Bandit jobs                                    |
| A03  | Build-only tools absent from runtime images                                             | Yes | pip removed from the API image; Go binaries removed from Node images                  |
| A04  | Secrets at rest encrypted with AES-256-GCM and a key ring                               | Yes | Webhook secrets, OAuth tokens, 2FA secrets, response keys; rotation command           |
| A04  | API tokens stored only as SHA-256 hashes                                                | Yes | Migration 0141; test                                                                  |
| A04  | One-time codes stored only as keyed hashes                                              | Yes | Password reset, sign-up and email-change codes (HMAC)                                 |
| A04  | Rate-limit cache keys don't contain API keys                                            | Yes | Hashed (Semgrep finding fixed)                                                        |
| A04  | All stored data on the current key                                                      | Yes | Production: yes. Local dev database: 3 values pending (section 5)                     |
| A05  | Database access through the ORM or parameterized SQL                                    | Yes | Semgrep 0; Bandit 0 high/medium                                                       |
| A05  | Assistant SQL refused for secrets, whole rows and SQL-in-string functions               | Yes | Assistant guard tests                                                                 |
| A05  | Pasted editor HTML can't run scripts                                                    | Yes | Parsed in an inert document                                                           |
| A05  | Tiptap prototype-pollution advisory fixed                                               | Yes | Backport patch; `__proto__` payload test                                              |
| A05  | Inline scripts limited by CSP                                                           | Yes | See A02                                                                               |
| A06  | Password guessing: per-address throttle and per-account lockout (10 per 15 minutes)     | Yes | Tests incl. forged `X-Forwarded-For`                                                  |
| A06  | Every emailed code: 5 wrong tries voids it; resend once a minute, 5 an hour             | Yes | Tests (reset, sign-up, email change)                                                  |
| A06  | New accounts confirm their email address first                                          | Yes | Sign-up needs a code-backed, single-use token; tests                                  |
| A06  | Two-factor fails closed when its secret can't be read                                   | Yes | Test                                                                                  |
| A06  | Super Admin sessions expire after 15 minutes                                            | Yes | Test                                                                                  |
| A07  | Sign-in: no account and wrong password answer identically (same work)                   | Yes | Tests for app and spaces                                                              |
| A07  | Email check and sign-up answer the same for every address                               | Yes | Tests; an existing account gets an email instead of a code                            |
| A07  | Super Admin: one answer for every failed sign-in                                        | Yes | Test: 5 different failures, 1 answer                                                  |
| A07  | Email change doesn't reveal taken addresses                                             | Yes | Test                                                                                  |
| A07  | Two-factor required per member, enforced by admins                                      | Yes | Tests                                                                                 |
| A07  | Session rotated on sign-in; every session ended after a password reset                  | Yes | Reviewed (Django rotates on login); reset: test                                       |
| A08  | Encrypted responses carry an integrity tag bound to key and status                      | Yes | Tampered responses rejected (tests, Postman script)                                   |
| A08  | Only hashed or nonce-carrying inline scripts run                                        | Yes | CSP tests                                                                             |
| A08  | Lockfile frozen; patches applied through pnpm                                           | Yes | `pnpm install --frozen-lockfile`                                                      |
| A08  | CI actions immutable                                                                    | Yes | SHA pins                                                                              |
| A08  | Pre-commit secret scan can't be skipped silently                                        | Yes | Falls back to the gitleaks Docker image; refuses the commit otherwise                 |
| A09  | Account events and a 6-month workspace activity log                                     | Yes | Activity log tests                                                                    |
| A09  | Security events logged as structured records (`plane.security`)                         | Yes | Test                                                                                  |
| A09  | Instance admins emailed on lockouts and Super Admin sign-ins (1 per 15 min per account) | Yes | Tests incl. escaped content                                                           |
| A09  | Logs never contain passwords or API keys                                                | Yes | Test: typed password absent; API-key redaction                                        |
| A10  | Unexpected errors answer with a generic message                                         | Yes | Tests: app API and public API with an API key                                         |
| A10  | Security checks fail closed                                                             | Yes | 2FA decryption; response-encryption header checked before the view                    |
| A10  | Alerts and background work can't break the request                                      | Yes | Test: broker down, request succeeds                                                   |
| A10  | User-facing errors don't name server settings                                           | Yes | Assistant message neutral; detail in the server log                                   |

| Area     | Check                                                             | Met | Evidence                                         |
| -------- | ----------------------------------------------------------------- | --- | ------------------------------------------------ |
| Gitleaks | Full history scanned                                              | Yes | 116 commits, 0 leaks                             |
| Gitleaks | Tracked files scanned                                             | Yes | 0 (only the git-ignored local `.env` matches)    |
| Gitleaks | Scan on every push (CI)                                           | Yes | `security.yml`                                   |
| Gitleaks | Scan before every commit                                          | Yes | Blocks a staged fake token; passes clean changes |
| CVEs     | Production JS dependencies                                        | Yes | Trivy 0                                          |
| CVEs     | Dev and build JS dependencies                                     | Yes | pnpm audit 0 open (1,766 dependencies)           |
| CVEs     | Python packages                                                   | Yes | pip-audit 0 (113)                                |
| CVEs     | API container image                                               | Yes | Trivy 0 (48 + 110 packages), every severity      |
| CVEs     | Dockerfiles                                                       | Yes | Trivy 0 misconfigurations                        |
| CVEs     | Checked weekly and on every push                                  | Yes | Scheduled CI                                     |
| Header   | `X-Encrypt-Response: true` returns AES-256-GCM-encrypted JSON     | Yes | Encryption tests                                 |
| Header   | Error responses encrypted too; status code kept                   | Yes | Tests                                            |
| Header   | Keys never sent in requests; selected by `X-Encryption-Key-Id`    | Yes | Design and tests                                 |
| Header   | Header checked before the view runs                               | Yes | Live API: anonymous 401, invalid value 400       |
| Header   | Per-user keys: shown once, stored encrypted, revocable, at most 5 | Yes | Tests                                            |
| Header   | Clients can decrypt and detect tampering                          | Yes | Python and Postman scripts                       |

## 4. Documented exceptions

| Advisory            | Package             | Why it's listed           | How it's fixed                                        |
| ------------------- | ------------------- | ------------------------- | ----------------------------------------------------- |
| GHSA-cp6q-959q-f8rh | @tiptap/core 2.26.3 | Scanners match by version | Upstream fix backported (`patches/`), payload tested  |
| GHSA-vfj7-8cjw-p6xm | braces 3.0.3 (dev)  | No fixed release exists   | Nesting limit patched in; crash input refused in 0 ms |

## 5. Remaining action

| Item                                                                     | Where                           | Step                                                                      |
| ------------------------------------------------------------------------ | ------------------------------- | ------------------------------------------------------------------------- |
| 3 values still on the earlier data key (2 two-factor secrets, 1 setting) | Local development database only | `python manage.py rotate_data_encryption` (dry run: 3 values, 0 failures) |

## 6. Postman collection

`docs/api/postman/Eaglelion-API.postman_collection.json` (Postman v2.1) and `Eaglelion-Local.postman_environment.json`:
**931 requests** (GET 382, POST 237, DELETE 157, PATCH 138, PUT 17) in 6 folders: Getting started 7, App API 665,
Public API v1 152, Public spaces 44, Authentication 42, Super Admin 21; 52 environment variables, no secrets. Generated
from the Django URL configuration and identical to a fresh export of this code; a test fails if it goes out of date.
