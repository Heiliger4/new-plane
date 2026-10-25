# Security & Authorization Policy: Time Tracking & KPI Module

## 1. Permission Matrix & Access Control Policy

Role-Based Access Control (RBAC) ensures developers cannot tamper with time tracking, manual overrides, state timer flags, or KPI configurations.

| Action                                                    |    Member     | Project Lead  |   Team Lead   | Admin / Owner |
| :-------------------------------------------------------- | :-----------: | :-----------: | :-----------: | :-----------: |
| **View Automatic Time**                                   |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |
| **View Manual Time**                                      |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |
| **View Effective Time**                                   |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |
| **Configure State Timer Flags (`is_timer_start`/`stop`)** | ❌ **Denied** |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |
| **Enter Manual Time Override**                            | ❌ **Denied** |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |
| **Modify / Clear Manual Time**                            | ❌ **Denied** |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |
| **View KPI Performance & Rewards**                        |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |
| **Create Open-Ended KPI Definitions**                     | ❌ **Denied** | ❌ **Denied** | ❌ **Denied** |    ✅ Yes     |
| **Configure Performance Levels**                          | ❌ **Denied** | ❌ **Denied** | ❌ **Denied** |    ✅ Yes     |
| **Configure Reward Rules (Salary %)**                     | ❌ **Denied** | ❌ **Denied** | ❌ **Denied** |    ✅ Yes     |
| **View Historical KPI Audit Snapshots**                   |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |    ✅ Yes     |

---

## 2. Backend Permission Enforcement Classes

```python
# apps/api/plane/api/permissions/time_tracking.py
from rest_framework.permissions import BasePermission
from plane.db.models import ProjectMember

class IsLeadOrAdminForTimeOverride(BasePermission):
    """
    Enforces that ONLY Project Leads, Team Leads, or Workspace Admins
    can apply manual time overrides or configure state timer flags.
    """
    def has_permission(self, request, view):
        if request.method in ["GET", "HEAD", "OPTIONS"]:
            return True

        workspace_slug = view.kwargs.get("slug")
        project_id = view.kwargs.get("project_id")

        member = ProjectMember.objects.filter(
            project_id=project_id,
            workspace__slug=workspace_slug,
            member=request.user,
            is_active=True
        ).first()

        if not member:
            return False

        # Role 20 = Admin, Role 15 = Project/Team Lead
        return member.role in [15, 20] or request.user.is_superuser
```

---

## 3. Non-Breaking Data Integrity & Single-State Enforcement Rules

1. **Strict Single-State Rule**:
   - Enforced at the model `save()` level in `StateTimerConfig`: setting `is_timer_start = True` on one state automatically sets `is_timer_start = False` on all other states in the same project.
   - Setting `is_timer_stop = True` on one state automatically sets `is_timer_stop = False` on all other states in the project.
2. **Automatic Tracking Protection**: `automatic_duration_seconds` is calculated purely from workflow state events and cannot be modified via REST endpoints.
3. **Audit Lineage**: Manual overrides record `manual_set_by = request.user`, timestamp, and override reason.
4. **Frozen Historical Evaluations**: `KPIEvaluation` saves a complete JSON snapshot of active configurations, ensuring past calculations remain accurate regardless of future KPI changes.
