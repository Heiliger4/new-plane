# Scripts

Run them from anywhere; each one works from the repo root.

```
scripts/
├── setup.sh   once per PC (safe to run again): tools, settings into Vault, dependencies, database.
│              --seed-demo: the demo workspaces (through the app's API; demo passwords in Vault)
│              --export:    this PC's database, uploads and settings into plane-backup/, to move to another PC
├── run.sh     the whole app, and every service's login (run.sh logins prints them again)
├── stop.sh    stops everything run.sh started (--app: only the app processes)
├── lib/       generate-secrets.py (used by setup.sh: this install's own random passwords)
└── qa/        smoke-routes.mjs (opens every main page in headless Chrome and reports problems),
               check-dockerignore.sh (the image build ignore files are identical)
```
