# 🧠 Context Architecture: Project-Scoped Teamspaces

## 1. Context Overview

This document provides system context for **Project-Scoped Teamspaces**. In `plane-custom`, Teamspaces are uniquely instantiated under specific projects (`/projects/[projectId]/teamspaces`), organizing team leads and team members to filter project work items while presenting all hosted features (overdue banners, relations, treemaps, info panels).

---

## 2. Monorepo Route & Component Mapping

```text
apps/web/app/(all)/[workspaceSlug]/(projects)/projects/(detail)/[projectId]/
├── pages/
│   └── page.tsx                                      # Main Project Pages (Includes Team pages shared to Project)
├── teamspaces/
│   ├── page.tsx                                      # List teamspaces for target project
│   └── [teamspaceId]/
│       ├── page.tsx                                  # Teamspace Overview & Work Items List
│       ├── work-items/page.tsx                       # Filtered Work Items table/board
│       ├── cycles/page.tsx                           # Aggregated project cycles for team members
│       ├── views/page.tsx                            # Team views
│       └── pages/
│           ├── page.tsx                              # Dedicated Teamspace Pages list
│           ├── [pageId]/page.tsx                     # Team Page Editor & View
│           └── modal/share-modal.tsx                 # 5-tier Page Sharing & Permission Modal
```

---

## 3. Active System Services & Endpoints

- 🌐 **Plane Web UI**: [http://localhost:3000](http://localhost:3000)
- 🐍 **Django API Backend**: [http://localhost:8000/api/](http://localhost:8000/api/)
- 👑 **Super Admin**: [http://localhost:3001/super-admin](http://localhost:3001/super-admin)
- 🪣 **MinIO S3**: [http://localhost:9000](http://localhost:9000)
- 🐰 **RabbitMQ**: [http://localhost:15672](http://localhost:15672)
- 🐘 **PostgreSQL DB**: `localhost:5433` (Database: `plane`)
