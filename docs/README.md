# Documentation

```
docs/
├── documentation/  engineering documentation: HLD, LLD, maintenance, testing, security, changelog and decisions
├── product/    the PRD and user guide (Markdown and PDF) and the workflow page (Eaglelion-Workflows.html)
├── features/   specifications of each custom feature: PRD, context, implementation, security and task list
├── guides/     how-to guides: system guide, hosted vs local, linting, Telegram
├── scripts/    day-to-day commands: dev/ (run and stop the stack), setup/ (new machine), qa/ (smoke checks)
└── api/
    └── postman/   the Postman collection and environment for every backend endpoint
```

Regenerate the Postman collection after changing the API:
`cd apps/api && python manage.py export_postman_collection` (it writes to `docs/api/postman`).
Security documents live in [`security/`](../security/README.md).
