# Scripts

Run them from anywhere; each one works from the repo root.

```
scripts/
├── setup.sh   once per PC (safe to run again): tools, settings into Vault, dependencies, database.
│              --seed-demo: the demo workspaces (seed/run.sh demo; the other seeds are in seed/, see its README)
│              --export:    this PC's database, uploads and settings into plane-backup/, to move to another PC
├── run.sh     the whole app (web, Super Admin, space, live, API, background jobs, Telegram bot, the containers,
│              Vault; --with-jenkins adds Jenkins in the background, off by default), then a table of every service's
│              address, port and where its login comes from (no passwords).
│              --prod: the web app as a production build (built at start, served by lib/serve-static.mjs):
│              use it on a server, where the development server makes every page load slowly
│              run.sh logins: the same with the passwords from Vault, also saved to docs/scripts/LOCAL-ACCESS.md
│              (git-ignored, readable by you only; made again on every run.sh logins)
├── services.sh every service of both copies on this PC (eagleup and plane-custom), numbered, with logins and a
│              live status (both|eagleup|plane-custom; --no-secrets hides the passwords). Also: run.sh services
├── stop.sh    stops everything run.sh started except the shared Vault (--app: only the app processes; --with-vault: Vault too)
├── lib/       generate-secrets.py (used by setup.sh: this install's own random passwords)
└── qa/        smoke-routes.mjs (opens every main page in headless Chrome and reports problems),
               check-dockerignore.sh (the image build ignore files are identical)
```
