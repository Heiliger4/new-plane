# 6. Changelog and Architecture Decisions

## 6.1 Changelog

Dates are when the work was merged into `main`. The full history is `git log main --first-parent`.

### 2026-10-21 (licence notices)

- **No licence notices in the code:** the owner decided the app is for internal use only, so the Plane Software
  copyright/AGPL headers were removed from every source file (about 4,200), along with the commercial-licence notice
  in `plane/utils/email.py`, the licence sections of the READMEs, the licence link in the API docs, and the
  `AGPL-3.0` licence field of every package (now `UNLICENSED`). The i18n type generator no longer writes a header.
  `LICENSE.txt` had already been removed. The origin of the code (Plane CE v1.4.2) is still recorded in
  `01-high-level-design.md` and ADR-1.

### 2026-10-21 (Plane links)

- **No more plane.so links:** the website link, the API docs contact and the Storybook brand point at
  eaglelionsystems.com; Plane's paid-plan links and the Upgrade button on the active sprints page are gone, as is the
  unused bulk-operations upgrade banner; the Dockerfiles no longer point at Plane's changelog; test addresses use
  `@eaglelionsystems.com`. The support address is contact@eaglelion.com. The CSP scripts no longer allow Microsoft Clarity (its session
  recorder was already gone), and the integration screens' example URLs no longer use Plane's domains. The Super Admin
  error page shows a plain message with a Reload button (and the 404 page for unknown routes) instead of a bare line.

### 2026-10-21 (the rest)

- **Coverage 93.2 % → 94.1 %** (1,997 tests), Jenkins floor 94 %: pages, the filter engine and both paginators,
  work item history inputs, KPI runs that fail, drafts, profile images, workspace members, finished-sprint snapshots,
  analytics periods, the Telegram client, API docs hooks, the assistant's quota handling, public boards, releases and
  public API modules.
- **Security fixes found on the way:**
  - the old direct upload routes (work item attachments, workspace files, personal files) skipped the file type and
    size checks and took any field from the request, so a file could be tied to another workspace's project, a work
    item or another person;
  - sub-items: a member could list the sub-items of another project's work item and move work items of other
    projects under any parent.
- Fixes (each was a server error): a teamspace's sprint list in a project with no sprints; a malformed page cursor on
  work item, intake and version lists (now 400); a workspace role that isn't a number (now 400); editing a sprint
  that doesn't exist (now 404); looking up a personal file by key.

### 2026-10-21 (the others)

- **Coverage 89.2 % → 93.2 %** (1,930 tests), Jenkins floor 93 %: profile and account screens, workspace and member
  pages, favorites and saved views, teamspace comments, views and pages, project settings and members, file assets,
  the filter engine and paging, KPI framework versions and data sources, the assistant's tools, link previews,
  invitation and email jobs, version history jobs, file copies, webhook delivery and the public pages.
- **Security fixes found on the way:**
  - editing a project membership could alter or soft-delete someone else's membership (now only role or status);
  - a sprint could pull in another project's work item (public API), and finished sprints could be rewritten in the
    app;
  - on a published board's intake, visitors saw every request, not only their own;
  - work item search showed guests work items they may not see (API and app); public API link edits skipped the
    checks new links get (`javascript:` links, moving a link to another work item);
  - favorites showed and accepted things the person can't open (names from other workspaces, private pages, others'
    views);
  - on a colleague's profile, guests saw work items and activity they may not see;
  - linked sign-in accounts returned their OAuth tokens; the only admin of a busy workspace or project could
    deactivate their account;
  - workspace logos and project covers skipped the admin rules, guests could change others' files, and files could
    be linked across projects.
- Fixes: only workspace admins release project identifiers; the workspace list failed on a missing slug;
  last-visited workspace crashed and offered workspaces the person isn't in; duplicate label names crashed (now a
  409); a missing project view is a 404.

### 2026-10-21 (critical areas)

- **Coverage 87.5 % → 89.2 %** (1,746 tests), Jenkins floor 89 %: the public API (members, invitations, stickies,
  imports, relations, projects, states, intake, cycles, modules, files), work item input checks, password change,
  two-factor helpers, profile editing, drafts, quick links, recent visits and `?expand=`.
- **Security fixes found on the way:**
  - the public API let workspace guests become project members or admins, accepted removed members, and kept any
    `created_by`/`created_at` sent in (now only workspace admins importing data may name another active member);
  - work item relations, attachments and the old file routes could reach other projects;
  - intake: a duplicate could point at a work item of another project, whose details were then shown; accepted
    intake items could be removed by any project member through the public API;
  - drafts could be put in projects of other workspaces or ones the person isn't in, with any sprint or module;
  - cycle owners and module leads could be anyone on the instance (public API and app);
  - profile editing could change account state (password-change flags, join date, bot type) and point the avatar
    or cover at any stored file; the forced-password lock already blocked the worst case;
  - recent visits kept showing names from projects the person was removed from.
- Fixes: a refused or failed public API state create cleared the project's default state, and setting a new default
  through PATCH left two; editing a cycle through the public API made the caller its owner; finished cycles could be
  rewritten by adding `sort_order`; a removed member could be a project's default assignee; non-numeric upload sizes
  crashed eight upload endpoints; `?expand=sub_issues` crashed work item detail.

### 2026-10-21 (earlier)

- **Page versions are commits:** saving while typing no longer makes versions (Plane's automatic versioning
  failed on every save: it read a field that doesn't exist); a Commit button in the page's version history saves what
  the editor shows as a version (cleaned like any page content, up to 100 kept per page). Only commits are listed;
  the old automatic versions stay stored but hidden (migration 0153).
- Copies of a page appear in the pages list at once; a page icon can be removed.
- Dead code removed (an unused exporter, an old copy of the page permission, a never-called version job); public
  boards grouped by dates or creator no longer crash; date-filter tests no longer fail at midnight UTC. Coverage
  87.5 %, floor 87 %.
- **Coverage 80.8 % → 86.6 %** (1,597 tests), Jenkins floor 86 %: tests for every operator command, the export jobs,
  KPI settings, sign-in providers, Super Admin settings, webhooks, notifications and invitations.
- **Security and privacy fixes found on the way:**
  - `update_bucket` made every stored file public; it is now a read-only check that never changes the bucket policy;
  - Super Admin sent stored secrets (SMTP password, OAuth client secrets, AI/Unsplash keys) to the browser and cached
    them; they now come back as a placeholder, and saving the placeholder keeps the secret;
  - a workspace member could raise an invitation to admin by editing it after inviting;
  - GitHub organization-only sign-in let in people with a pending (not accepted) invitation;
  - webhook listings returned every signing secret (now only on create/regenerate);
  - guests could read everyone's KPI scores through the older performance endpoints (scores are shared with members
    and admins; guests see their own).
- Fixes: `create_project_member` defaulted to admin and crashed on refusals; snoozed notifications came back never
  (inverted filter); token expiry dates for Google/GitHub; the demo-data generator crashed with few modules; a
  two-factor test failed when a run crossed a 30-second step.

### 2026-10-20

- **One workspace estimate scale** replaces KPI task weights: six levels (Points or Categories templates, or custom
  names), admin-only, with dated KPI points; projects follow it read-only; only admins and leads set estimates, which
  lock once work starts; charts add up KPI points. Task weight tables removed (migrations 0151, 0152).
- **Privacy:** removed Plane's telemetry, PostHog event tracking (which included invitees' emails), the GitHub
  version check and Microsoft Clarity; the public instance endpoint returns only the setup flag; no outside emoji
  CDN or Google Fonts; emails load nothing from outside servers.
- **Eaglelion-branded emails** on one shared layout; email subjects and the default sender no longer say "Trama"
  or use a plane.so address.
- **Security and correctness fixes found by the test push** (coverage 65 % → 80 %, full suite and coverage floor
  now in Jenkins):
  - generic routes skipped role checks: `PUT` on work items, comments, sprints, modules, projects and views,
    creating views, intake read/rename; a POST on an existing project (archive and labels through the public API,
    publishing a project) needed only workspace membership;
  - project invitations: listed with tokens to anyone signed in; accepting re-activated another project instead of
    joining the invited one; sending crashed;
  - files: download, restore and copy of other projects' files (app and public API), project cover upload error;
  - public boards: comments, reactions and votes could target other projects' work items; votes ignored the switch;
  - saved analytic views ran their stored query unfiltered and across workspaces (field-path oracle);
  - drafts could be published by someone else or into a project the person isn't in;
  - member preferences were readable and writable for anyone in the project; removing a project's only admin from
    the workspace wasn't refused; workflow states were editable by members and guests;
  - crashes: public-page Google/GitHub/GitLab sign-in, sign-in without a User-Agent, invalid email on "send me a
    code", intake creation, intake and date filters in saved views; auto-close used another project's state;
  - page mention clean-up touched other pages; the never-registered estimate API was removed.
- **Admin-only archive and publish:** only project admins archive or restore a project and publish, change or stop
  its public page (members could before through the API). A published board can't be reached or moved from another
  project's URL; the published intake must be the project's own, and public requests only go into it; publishing
  with an intake no longer crashes.
- **Starter project is local:** the tutorial a new workspace gets no longer loads images from `media.docs.plane.so`,
  emoji from `cdn.jsdelivr.net` or a cover from Unsplash, has no links to Plane's docs, and says Eaglelion and
  Sprints (a test keeps outside links out).
- The profile card's percentage now explains itself: it is the person's own assigned work items that are done, not
  the project's progress (which the dashboard shows).

### 2026-10-19

- Workspace admins are admins in every project; no page flash after sign-in.
- Intake: choose the state when accepting a request; teamspace flags for who decides intake.
- Permissions and UI batch: page sharing with view-only access, member self-deactivation rules, invite form.
- Burgundy-and-gold light theme for the sign-in pages.
- Redis survives restarts (config written fresh each start).

### 2026-10-18

- **HashiCorp Vault** for all settings and secrets; apps read them at start; no `.env` files.
- **Jenkins CI** with Semgrep instead of CodeQL; GitHub Actions turned off.
- Development stack locked down: random passwords for every service, Redis password, everything on 127.0.0.1;
  pgAdmin login in Vault; a reliable `stop.sh`.

### 2026-10-17

- Repository restructured (`infrastructure/`, `security/`, `docs/scripts/`).
- Two-factor per workspace; saved views private; only teamspace members are scored; teamspace scores.
- Telegram v2 (self-hosted Bot API server, mentions), inbox as a panel, archives, announcements.
- Security audit items closed; Postman collection for the whole API; PRD and user guide.

### 2026-10-16

- Security hardening: encryption at rest, encrypted API responses, CI scanning, 8-hour sessions, 15-minute Super Admin,
  workspace 2FA, 6-month activity log, password-reset codes, two-factor per member, admin-managed notifications.
- Announcements with banners; Eaglelion logo everywhere; activity log export.

### 2026-10-15

- Workspace activity log (sign-ins and account events, tabs, filters); link previews; new-PC setup scripts.
- C-Suite role and **Griffin** AI assistant; strict two-factor; Eaglelion branding.

### 2026-10-14

- **KPI framework** (versioned templates, weighted dimensions, ratings, points), roles, executive dashboard, global
  teamspaces, home and analytics redesign.

### 2026-10-07 – 2026-10-13

- Initial import of **Plane Community Edition v1.4.2**; dev launcher scripts; MinIO signed upload fixes;
  project-scoped teamspaces; Plane branding removed; development performance work.

## 6.2 Architecture decisions

Each record: the context, the decision, and what it costs us.

### ADR-1: Build on Plane Community Edition

- **Context:** we needed work items, sprints, pages and a real-time editor quickly, and a base we could own.
- **Decision:** fork Plane CE v1.4.2 (AGPL-3.0) and add Eaglelion features around its core.
- **Consequences:** a proven core and editor from day one. We carry its stack (Django + React monorepo) and must keep
  the AGPL obligations; Plane's own cloud features, telemetry and branding had to be removed.

### ADR-2: Vault as the only store of settings and secrets

- **Context:** secrets lived in `.env` files on disk, readable by anything on the machine and easy to leak.
- **Decision:** HashiCorp Vault holds every setting; apps start through `vault-run.py` with a read-only, short-lived
  login; Compose gets files only in memory, deleted afterwards.
- **Consequences:** one audited, versioned place for settings and no plaintext secrets on disk. Vault must be running
  and unsealed before anything starts, and it is now the single copy: losing it and its keys means losing the
  settings, so it needs backups.

### ADR-3: Jenkins on our own machine, not GitHub Actions

- **Context:** GitHub Actions and CodeQL were failing and ran our code on someone else's machines.
- **Decision:** Jenkins in Docker with every check in throwaway containers on a private Docker daemon, configuration
  as code, Semgrep for code scanning.
- **Consequences:** CI under our control, nothing sent out. It needs a lot of memory, so it isn't run alongside the
  dev stack, and it only checks (no deployment yet).

### ADR-4: Localhost-only development, one proxy in production

- **Decision:** in development every service binds to 127.0.0.1; in production only the Caddy proxy is public.
- **Consequences:** nothing is reachable from the network by accident. Sharing a dev instance needs a tunnel
  (ngrok, testing only, kept on its own branch that never reaches `main`).

### ADR-5: One estimate scale for planning and KPI scoring

- **Context:** estimates (planning) and task weights (KPI) told the same story twice, per project and per workspace.
- **Decision:** one six-level workspace scale; each level's position gives its KPI points (dated, admin-editable);
  projects get read-only copies so all of Plane's estimate features keep working; charts add up KPI points.
- **Consequences:** one value to set, fair across projects, past scores never change. Projects can no longer have
  their own scales, and Time scales are gone.

### ADR-6: Workspace admins are always project admins

- **Decision:** a workspace admin is admin in every project; members can be made project admins by workspace admins;
  guests stay guests.
- **Consequences:** admins never get locked out of a project; guests (outside people) can't manage projects.

### ADR-7: Nothing leaves the servers without an explicit choice

- **Context:** for enterprise use, data must not go to third parties silently.
- **Decision:** remove telemetry, analytics, session recording, version checks and outside content in pages and
  emails; keep only integrations an admin turns on (section 5.4).
- **Consequences:** no usage insight from outside tools; any future analytics must be self-hosted.

### ADR-8: Defence in depth for authentication

- **Decision:** per-workspace 2FA, 8-hour sessions, 15-minute audited Super Admin, forced password change for admin-made
  accounts, origin checks plus CSRF, encrypted columns, optional encrypted API responses, a 6-month activity log.
- **Consequences:** more prompts for people (2FA, re-sign-in) in exchange for a much smaller blast radius.

### ADR-9: KPI scores are snapshots

- **Decision:** scores are calculated nightly or on demand into `kpi_score_snapshots`; KPI template versions and
  estimate points are dated.
- **Consequences:** scorecards are stable and explainable; changing rules never rewrites history. Data changed after
  a calculation shows up only at the next run.

### ADR-10: Branded emails with an attached logo

- **Decision:** one email layout; the logo is attached to the message (`cid:`) instead of hosted.
- **Consequences:** emails show the brand in every client without loading anything from a server, at the cost of a
  few kilobytes per email.

### ADR-11: No self sign-up; admins create accounts

- **Context:** new members should only join through an admin, not by registering themselves on the web app or the
  public site (`/spaces`).
- **Decision:** the server refuses to create an account unless the address has a pending workspace invitation, and
  never on the public site, whatever Super Admin's `ENABLE_SIGNUP` says (`signup_allowed` in
  `plane/authentication/signup_verification.py`, used by every sign-up path: password, emailed code, OAuth). Admins
  create accounts with "Create account directly" (`docs/features/admin-user-creation`). The public site only signs in;
  Super Admin shows sign-up as closed instead of a toggle. Answers stay the same for every address (no account
  disclosure).
- **Consequences:** an invited person without an account can still make it to accept the invitation (web `/sign-up`);
  everyone else gets their account from an admin.

### ADR-12: `eagleup` runs apart from the older copy, starting empty

- **Context:** the stack ran under the old project name `plane-custom` and shared its containers, volumes, Vault and
  Jenkins with an older copy of the project (`/home/zero/Videos/plane-custom`), so the two couldn't run at once and a
  change in one reached the other.
- **Decision:** everything of this copy has its own name and ports. The compose project is `eagleup` (containers and
  volumes `eagleup_*`, starting with an empty database and bucket); Vault is `eagleup-vault` on 18200 with its own keys
  (`infrastructure/vault/.secrets/`); Jenkins is `eagleup-jenkins` on 18080, reading the repo at `/repos/eagleup.git`.
  The app runs on the host as before, on 13000 (web), 13001 (Super Admin), 13002 (space), 13100 (live) and 18000
  (API); the containers on 15433, 16379, 25672/25673, 19000/19090, 15050 and 15540. `stop.sh` stops only this copy's
  processes and containers, and Vault only with `--with-vault`. The settings were copied once from the older copy's
  Vault (`infrastructure/vault/scripts/copy-env.py`, which only reads it), with the ports moved and the Telegram bot
  token left empty: one token polled by two copies makes both fail.
- **Consequences:** both copies run side by side. The old `plane-custom_*` volumes, Vault and Jenkins stay as they were.
  A new install sets up Super Admin at `/super-admin/` first; the demo data comes from `seed/run.sh`. The Telegram bot
  needs this copy's own bot token in Vault (api: `TELEGRAM_BOT_TOKEN`).

Add a record here for each new decision: context, decision, consequences.
