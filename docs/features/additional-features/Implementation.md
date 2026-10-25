# Technical Implementation Plan: Time Tracking & KPI Module

## 1. Codebase Touchpoints & Integration Map

This feature module touches 6 specific subsystems across the **Plane Custom** monorepo:

```text
1. CONFIGURATION TOUCHPOINT (apps/admin & apps/web)
   ├── State Settings UI: Renders is_timer_start and is_timer_stop toggles on Project States.
   └── Admin Settings UI: Renders open-ended KPI & Reward configurator.

2. DASHBOARD TOUCHPOINT (apps/web)
   ├── EmployeeOfTheMonthWidget.tsx: Renders top developer banner on Main Dashboard.
   └── DeveloperKPIScorecard.tsx: Renders developer performance metrics.

3. PERMISSION TOUCHPOINT (apps/api & apps/web)
   ├── IsLeadOrAdminForTimeOverride: DRF Permission class checking ProjectMember.role (15=Lead, 20=Admin).
   └── UI Action Guards: Hides manual override modal from regular members.

4. ISSUE DETAIL TOUCHPOINT (apps/web)
   └── IssueTimeTrackingCard.tsx: Displays Automatic, Manual, and Effective Time on Issue Sidebar.

5. SIGNALS & CELERY TOUCHPOINT (apps/api)
   ├── time_tracking_signals.py: Handles post_save events for is_timer_start and is_timer_stop.
   └── kpi_evaluation_task.py: Celery async worker calculating Task Count, Efficiency & Quality scores.

6. SHARED TYPES & STORES TOUCHPOINT (packages/)
   ├── packages/types/src/: Shared TypeScript interfaces.
   ├── packages/constants/src/: Shared KPI metric constants.
   └── packages/shared-state/src/: MobX reactive state stores.
```

---

## 2. Dependencies Identified in Base Repository

| Dependency / Tool  | Version / Standard         | Integration Role                                           |
| :----------------- | :------------------------- | :--------------------------------------------------------- |
| **Node.js**        | `>=22.18.0`                | Host JavaScript runtime                                    |
| **pnpm**           | `9.15.0`                   | Monorepo workspace package manager                         |
| **Python**         | `3.12.x`                   | Backend runtime (`apps/api`)                               |
| **Django**         | `5.2.15`                   | ORM, REST Framework & Signals                              |
| **PostgreSQL**     | `15.7-alpine`              | Primary relational database (port 5433)                    |
| **Redis / Valkey** | `7.2.11-alpine`            | Cache & Celery broker                                      |
| **RabbitMQ**       | `3.13.6-management-alpine` | Message queue for Celery async tasks                       |
| **MinIO**          | `latest`                   | S3-compatible local asset storage                          |
| **Turborepo**      | `2.9.18`                   | Build orchestrator (`pnpm build`)                          |
| **React Router**   | `v7`                       | Client frontend framework (`apps/web`, `apps/admin`)       |
| **MobX**           | `6.x`                      | Client reactive state management (`packages/shared-state`) |

---

## 3. Database Schema Design (Minimal Additive Models)

### 3.1. Model: `StateTimerConfig` (`apps/api/plane/db/models/state_timer.py`)

```python
from django.db import models
from plane.db.models import ProjectBaseModel

class StateTimerConfig(ProjectBaseModel):
    state = models.OneToOneField(
        "db.State",
        on_delete=models.CASCADE,
        related_name="timer_config"
    )
    is_timer_start = models.BooleanField(default=False)
    is_timer_stop = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        # Enforce Single-State Rule per project
        if self.is_timer_start:
            StateTimerConfig.objects.filter(
                project=self.project,
                is_timer_start=True
            ).exclude(pk=self.pk).update(is_timer_start=False)

        if self.is_timer_stop:
            StateTimerConfig.objects.filter(
                project=self.project,
                is_timer_stop=True
            ).exclude(pk=self.pk).update(is_timer_stop=False)

        super().save(*args, **kwargs)
```

---

### 3.2. Model: `IssueTimeTracking` (`apps/api/plane/db/models/time_tracking.py`)

```python
from django.db import models
from plane.db.models import ProjectBaseModel

class IssueTimeTracking(ProjectBaseModel):
    issue = models.OneToOneField(
        "db.Issue",
        on_delete=models.CASCADE,
        related_name="time_tracking"
    )
    auto_start_time = models.DateTimeField(null=True, blank=True)
    auto_stop_time = models.DateTimeField(null=True, blank=True)
    automatic_duration_seconds = models.BigIntegerField(default=0)
    is_timer_running = models.BooleanField(default=False)

    # Manual Lead/Admin Override
    manual_duration_seconds = models.BigIntegerField(null=True, blank=True)
    manual_set_by = models.ForeignKey(
        "db.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="manual_time_overrides"
    )
    manual_set_at = models.DateTimeField(null=True, blank=True)
    manual_reason = models.TextField(blank=True, null=True)

    @property
    def effective_duration_seconds(self):
        if self.manual_duration_seconds is not None:
            return self.manual_duration_seconds
        return self.automatic_duration_seconds

    @property
    def is_manually_overridden(self):
        return self.manual_duration_seconds is not None
```

---

### 3.3. Models: `KPIDefinition`, `KPIPerformanceLevel`, `KPIReward`, `KPIEvaluation` (`apps/api/plane/db/models/kpi.py`)

```python
from django.db import models
from plane.db.models import ProjectBaseModel

class KPIDefinition(ProjectBaseModel):
    METRIC_TYPES = [
        ("TASK_COUNT", "Task Count Volume Metric"),
        ("TASK_TIME_EFFICIENCY", "Task Time Efficiency Metric"),
        ("LOW_BUG_COUNT", "Minimal Issues Logged Quality Metric"),
        ("CUSTOM_FORMULA", "Custom Configurable Expression"),
    ]

    name = models.CharField(max_length=255)
    code = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    metric_type = models.CharField(max_length=50, choices=METRIC_TYPES)
    target_value = models.DecimalField(max_digits=12, decimal_places=2, default=100.0)
    is_active = models.BooleanField(default=True)

class KPIPerformanceLevel(ProjectBaseModel):
    kpi = models.ForeignKey(KPIDefinition, on_delete=models.CASCADE, related_name="levels")
    name = models.CharField(max_length=100) # Open-ended: e.g. Tier 1, Tier 2, High Performer
    min_score = models.DecimalField(max_digits=8, decimal_places=2)
    max_score = models.DecimalField(max_digits=8, decimal_places=2)
    color_hex = models.CharField(max_length=20, default="#3B82F6")

class KPIReward(ProjectBaseModel):
    REWARD_TYPES = [
        ("SALARY_INCREASE", "Percentage Salary Increase (e.g. 5%)"),
        ("POINTS", "Points Allocation"),
        ("EMPLOYEE_OF_THE_MONTH", "Employee of the Month Spotlight"),
        ("CUSTOM", "Custom Perk Description"),
    ]
    performance_level = models.ForeignKey(KPIPerformanceLevel, on_delete=models.CASCADE, related_name="rewards")
    reward_type = models.CharField(max_length=50, choices=REWARD_TYPES)
    reward_value = models.CharField(max_length=255) # e.g., "5% Salary Increase"

class CodeReviewLog(ProjectBaseModel):
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="code_reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_given")
    lead_or_director = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="reviews_supervised")
    comments_count = models.PositiveIntegerField(default=0)
    approval_status = models.CharField(max_length=32, default="pending") # approved, changes_requested, pending
    review_duration_seconds = models.BigIntegerField(default=0)

class UnderperformanceFlag(ProjectBaseModel):
    developer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="underperformance_flags")
    team_lead = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="flags_to_review")
    director = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="director_flags")
    evaluation = models.ForeignKey("KPIEvaluation", on_delete=models.CASCADE, related_name="underperformance_snapshots")
    status = models.CharField(max_length=32, default="active") # active, coaching_in_progress, resolved
    action_plan_notes = models.TextField(blank=True)

class AwardImage(ProjectBaseModel):
    title = models.CharField(max_length=255)
    image_url = models.URLField(max_length=1024) # MinIO / S3 stored image URL
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict)

class DeveloperPointRule(ProjectBaseModel):
    TRIGGER_CHOICES = [
        ("TASK_COMPLETED_EARLY", "Task Completed Early"),
        ("HIGH_PRIORITY_TASK_CLOSED", "Urgent/High Priority Task Closed"),
        ("ZERO_BUGS_IN_RELEASE", "Zero Bug Release Shipped"),
        ("CODE_REVIEW_APPROVED", "Code Review Approved"),
        ("ON_TIME_DELIVERY_STREAK", "On-Time Delivery Streak"),
        ("REGRESSION_BUG_LOGGED", "Regression Bug Logged Penalty"),
    ]
    name = models.CharField(max_length=255)
    trigger_event = models.CharField(max_length=64, choices=TRIGGER_CHOICES)
    points_delta = models.IntegerField() # Positive (+50) or Negative (-20)
    multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=1.0)
    is_active = models.BooleanField(default=True)

class DeveloperPointLedger(ProjectBaseModel):
    developer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="point_ledger")
    rule = models.ForeignKey(DeveloperPointRule, on_delete=models.SET_NULL, null=True)
    points_awarded = models.IntegerField()
    reason = models.CharField(max_length=255)
    issue = models.ForeignKey("db.Issue", on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
```

### 3.4. Frontend Component: `EmployeeOfTheMonthMotionWidget.tsx` (`apps/web/core/components/dashboard/`)

- **Location**: Rendered on Main Dashboard (`apps/web/app/(all)/[workspaceSlug]/page.tsx`).
- **Features**:
  - **Motion Carousel**: CSS/Framer Motion randomized animation loop supporting configurable (>3) award pictures.
  - **Winner Spotlight**: Displays top developer avatar, name, total KPI score, efficiency %, quality rating, and bonus badge.
  - **Dynamic Leaderboard**: Animated list ranking Top 3/5/10 developers with real-time MobX state updates and Gold/Silver/Bronze badges.

---

## 4. State Timer Signal Listener

```python
# apps/api/plane/bgtasks/time_tracking_signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from plane.db.models import Issue, IssueTimeTracking

@receiver(post_save, sender=Issue)
def handle_issue_state_timer(sender, instance, created, **kwargs):
    tracking, _ = IssueTimeTracking.objects.get_or_create(
        issue=instance,
        defaults={"project": instance.project, "workspace": instance.workspace}
    )

    if not instance.state:
        return

    timer_config = getattr(instance.state, "timer_config", None)
    is_start = timer_config.is_timer_start if timer_config else (instance.state.group == "in_progress")
    is_stop = timer_config.is_timer_stop if timer_config else (instance.state.group in ["completed", "cancelled"])

    if is_start and not tracking.is_timer_running:
        tracking.auto_start_time = timezone.now()
        tracking.is_timer_running = True
        tracking.save()
    elif is_stop and tracking.is_timer_running:
        now = timezone.now()
        elapsed = int((now - tracking.auto_start_time).total_seconds())
        tracking.automatic_duration_seconds += elapsed
        tracking.auto_stop_time = now
        tracking.is_timer_running = False
        tracking.save()
```
