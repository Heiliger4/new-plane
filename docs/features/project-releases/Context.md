# 🧠 Context Architecture: Project Releases

## 1. Context Overview

This document provides system context for **Project Releases** in `plane-custom`.

Project Releases are version containers (`Project` $\rightarrow$ `ProjectRelease`) for grouping and shipping deliverables within a single project. They operate alongside Cycles (sprints) and Modules (feature groupings), providing version tags (e.g. `v1.0.0`), target/actual delivery dates, a release lead, live state-driven progress bars, and dedicated rich-text changelogs.

---

## 2. Monorepo Route & Component Mapping

```text
apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/
├── releases/
│   ├── page.tsx                                      # Releases dashboard list (grouped by status)
│   └── [releaseId]/
│       ├── page.tsx                                  # Release Detail Dashboard
│       ├── overview/page.tsx                         # Overview tab (Progress, description, properties)
│       ├── scope/page.tsx                            # Scope tab (Work items table & add modal)
│       └── changelog/page.tsx                        # Changelog tab (Rich-text block editor)
```

---

## 3. Active System Services & Endpoints

- 🌐 **Plane Web UI**: [http://localhost:3000](http://localhost:3000)
- 🐍 **Django API Backend**: [http://localhost:8000/api/](http://localhost:8000/api/)
- 👑 **Super Admin**: [http://localhost:3001/super-admin](http://localhost:3001/super-admin)
- 🪣 **MinIO S3**: [http://localhost:9000](http://localhost:9000)
- 🐰 **RabbitMQ**: [http://localhost:15672](http://localhost:15672)
- 🐘 **PostgreSQL DB**: `localhost:5433` (Database: `plane`)
