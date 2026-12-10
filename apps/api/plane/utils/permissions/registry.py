"""
Feature permissions that workspace roles grant on top of their base Eaglelion role.

the built-in access checks (Admin 20 / Member 15 / Guest 5) are untouched: every role has a base
role and members always carry it. Features added in this fork check these permissions instead of a
fixed role, so admins can hand them to any role by ticking a box. Add a permission with
`register_permission(...)` and check it with plane.utils.permissions.access.has_permission.
"""

# Python imports
from dataclasses import dataclass

ADMIN, MEMBER, GUEST = 20, 15, 5
BASE_ROLE_LABELS = {ADMIN: "Admin", MEMBER: "Member", GUEST: "Guest"}


@dataclass(frozen=True)
class FeaturePermission:
    key: str
    label: str
    description: str
    group: str
    # Guests never get permissions that expose other people's data or change workspace config
    allow_guest: bool = False
    # When set, only the built-in role with this key holds the permission (not even Admin)
    exclusive_to: str | None = None
    # Held only by the roles it is ticked for, Admin-based roles included (they don't get it automatically)
    explicit: bool = False

    def describe(self):
        return {
            "key": self.key,
            "label": self.label,
            "description": self.description,
            "group": self.group,
            "allow_guest": self.allow_guest,
            "exclusive_to": self.exclusive_to,
            "explicit": self.explicit,
        }


PERMISSION_REGISTRY = {}


def register_permission(permission):
    if permission.key in PERMISSION_REGISTRY:
        raise ValueError(f"Permission '{permission.key}' is already registered")
    PERMISSION_REGISTRY[permission.key] = permission
    return permission


def list_permissions():
    return list(PERMISSION_REGISTRY.values())


KPI_VIEW_ALL_SCORES = "kpi.view_all_scores"
KPI_RECALCULATE = "kpi.recalculate"
KPI_MANAGE_TEMPLATES = "kpi.manage_templates"
KPI_RATE_TEAM_LEADS = "kpi.rate_team_leads"
KPI_ASSIGN_DIRECTORS = "kpi.assign_directors"
PERFORMANCE_MANAGE_SPOTLIGHT = "performance.manage_spotlight"
ROLES_MANAGE = "roles.manage"
EXECUTIVE_DASHBOARD_VIEW = "dashboard.view_executive"
ASSISTANT_USE = "assistant.use"
ANALYTICS_VIEW = "analytics.view"
ACTIVITY_LOG_VIEW = "activity_log.view"
PROJECTS_VIEW_ALL = "projects.view_all"
PAGES_UPLOAD_DOCUMENTS = "pages.upload_documents"
PAGES_REMOVE_DOCUMENTS = "pages.remove_documents"
DEADLINES_CHANGE_PASSED = "deadlines.change_passed_date"

register_permission(
    FeaturePermission(
        EXECUTIVE_DASHBOARD_VIEW,
        "View Executive Dashboard",
        "See the Dashboard with project health, sprint and module progress, and teamspace workload.",
        "Dashboard & analytics",
        # Still limited to the projects and teamspaces the person can already see
        allow_guest=True,
    )
)
register_permission(
    FeaturePermission(
        ANALYTICS_VIEW,
        "View Analytics",
        "Open the Analytics page: the workspace pulse, work item trends, people and project insights.",
        "Dashboard & analytics",
    )
)

register_permission(
    FeaturePermission(
        PROJECTS_VIEW_ALL,
        "See all projects",
        "See and open every project in the workspace without being added to each one. They aren't listed as "
        "project members; adding them to a project makes them a member there.",
        "Projects",
    )
)

register_permission(
    FeaturePermission(
        PAGES_UPLOAD_DOCUMENTS,
        "Upload documents to pages",
        "Attach documents (PDF, Word, Excel and other files) to the pages they can edit, in the page's Documents "
        "tab, and remove the ones they uploaded. Everyone who can open the page can download them.",
        "Pages",
    )
)
register_permission(
    FeaturePermission(
        PAGES_REMOVE_DOCUMENTS,
        "Remove documents from pages",
        "Remove any document attached to the pages they can edit, including ones other people uploaded.",
        "Pages",
    )
)

register_permission(
    FeaturePermission(
        KPI_VIEW_ALL_SCORES,
        "View everyone's KPI scores",
        "Everyone in the workspace except guests already sees the whole leaderboard and anyone's scorecard; "
        "kept for existing roles.",
        "Engineering KPIs",
    )
)
register_permission(
    FeaturePermission(
        KPI_RECALCULATE,
        "Recalculate KPI scores",
        "Start a KPI recalculation from the leaderboard.",
        "Engineering KPIs",
    )
)
register_permission(
    FeaturePermission(
        KPI_MANAGE_TEMPLATES,
        "Manage KPI templates",
        "Create templates, and edit and enforce versions.",
        "Engineering KPIs",
    )
)
register_permission(
    FeaturePermission(
        KPI_RATE_TEAM_LEADS,
        "Rate team leads as director",
        "Can be assigned as a teamspace director and rate that teamspace's lead.",
        "Engineering KPIs",
    )
)
register_permission(
    FeaturePermission(
        KPI_ASSIGN_DIRECTORS,
        "Assign directors",
        "Choose the director of each teamspace.",
        "Engineering KPIs",
    )
)
register_permission(
    FeaturePermission(
        PERFORMANCE_MANAGE_SPOTLIGHT,
        "Manage Employee of the Month",
        "Change the spotlight settings and award pictures.",
        "Performance",
    )
)
register_permission(
    FeaturePermission(
        ASSISTANT_USE,
        "Use Griffin, the AI assistant",
        "Ask questions about all of the company's data. Read-only; only the C-Suite has it.",
        "AI assistant",
        exclusive_to="ceo",
    )
)
register_permission(
    FeaturePermission(
        DEADLINES_CHANGE_PASSED,
        "Change a passed due date",
        "Move a work item's due date after it has passed, without asking in Approvals. Everyone else asks for a "
        "new date there. Admins hold it only when it is ticked for their role.",
        "Deadlines",
        explicit=True,
    )
)
register_permission(
    FeaturePermission(
        ACTIVITY_LOG_VIEW,
        "View the activity log",
        "See every change made in the workspace over the last six months: who did what, where and when.",
        "Administration",
    )
)
register_permission(
    FeaturePermission(
        ROLES_MANAGE,
        "Manage roles & permissions",
        "Create roles, change their permissions and assign them to members.",
        "Administration",
    )
)


@dataclass(frozen=True)
class BuiltInRole:
    key: str
    name: str
    description: str
    base_role: int
    permissions: tuple


# Admin always holds every permission; its row is shown for completeness and cannot be changed.
BUILT_IN_ROLES = (
    BuiltInRole("admin", "Admin", "Full access to the workspace.", ADMIN, ()),
    BuiltInRole(
        "ceo",
        "C-Suite",
        "Everything an Admin can do, plus Griffin, the AI assistant.",
        ADMIN,
        (ASSISTANT_USE,),
    ),
    BuiltInRole("member", "Member", "Works in projects they are added to.", MEMBER, (ANALYTICS_VIEW,)),
    BuiltInRole(
        "director",
        "Director",
        "An admin who sees every project in the workspace and rates teamspace leads.",
        ADMIN,
        (KPI_RATE_TEAM_LEADS, KPI_VIEW_ALL_SCORES, ANALYTICS_VIEW),
    ),
    BuiltInRole("guest", "Guest", "Limited access to projects they are invited to.", GUEST, ()),
)
BUILT_IN_KEY_BY_BASE = {ADMIN: "admin", MEMBER: "member", GUEST: "guest"}
