# Django imports
from django.db import models
from django.template.defaultfilters import slugify
from django.db.models import Q

# Module imports
from .project import ProjectBaseModel
from plane.db.mixins import SoftDeletionManager


class StateGroup(models.TextChoices):
    BACKLOG = "backlog", "Backlog"
    UNSTARTED = "unstarted", "Unstarted"
    STARTED = "started", "Started"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"
    # Paused work: still open (counted as pending), shown between Started and Completed
    ON_HOLD = "on_hold", "On Hold"
    TRIAGE = "triage", "Triage"


# Default states
DEFAULT_STATES = [
    {
        "name": "Backlog",
        "color": "#60646C",
        "sequence": 15000,
        "group": StateGroup.BACKLOG.value,
        "default": True,
    },
    {
        "name": "Todo",
        "color": "#60646C",
        "sequence": 25000,
        "group": StateGroup.UNSTARTED.value,
    },
    {
        "name": "In Progress",
        "color": "#F59E0B",
        "sequence": 35000,
        "group": StateGroup.STARTED.value,
    },
    {
        "name": "Internal On Hold",
        "system_key": "internal_on_hold",
        "color": "#A855F7",
        "sequence": 40000,
        "group": StateGroup.ON_HOLD.value,
    },
    {
        "name": "3rd Party On Hold",
        "system_key": "third_party_on_hold",
        "color": "#8B5CF6",
        "sequence": 41000,
        "group": StateGroup.ON_HOLD.value,
    },
    {
        "name": "Parked",
        "system_key": "parked",
        "color": "#7C6FA0",
        "sequence": 42000,
        "group": StateGroup.ON_HOLD.value,
    },
    {
        "name": "Done",
        "color": "#46A758",
        "sequence": 45000,
        "group": StateGroup.COMPLETED.value,
    },
    {
        "name": "Cancelled",
        "color": "#9AA4BC",
        "sequence": 55000,
        "group": StateGroup.CANCELLED.value,
    },
    {
        "name": "Triage",
        "color": "#4E5355",
        "sequence": 65000,
        "group": StateGroup.TRIAGE.value,
    },
]


# Built-in states (system_key set) that the dashboard relies on: they can be reordered within their group and made
# the default, but not renamed, recoloured, moved to another group or deleted
LOCKED_STATE_FIELDS = ("name", "color", "group", "description")
LOCKED_STATE_ERROR = "This is a built-in state: it can be reordered but not changed or deleted."


class StateManager(SoftDeletionManager):
    """Default manager - excludes triage states"""

    def get_queryset(self):
        return super().get_queryset().exclude(group=StateGroup.TRIAGE.value)


class TriageStateManager(SoftDeletionManager):
    """Manager for triage states only"""

    def get_queryset(self):
        return super().get_queryset().filter(group=StateGroup.TRIAGE.value)


class State(ProjectBaseModel):
    name = models.CharField(max_length=255, verbose_name="State Name")
    description = models.TextField(verbose_name="State Description", blank=True)
    color = models.CharField(max_length=255, verbose_name="State Color")
    slug = models.SlugField(max_length=100, blank=True)
    sequence = models.FloatField(default=65535)
    group = models.CharField(
        choices=StateGroup.choices,
        default=StateGroup.BACKLOG,
        max_length=20,
    )
    is_triage = models.BooleanField(default=False)
    default = models.BooleanField(default=False)
    external_source = models.CharField(max_length=255, null=True, blank=True)
    external_id = models.CharField(max_length=255, blank=True, null=True)
    # Set on built-in states (e.g. "internal_on_hold"), which can't be changed or deleted; see LOCKED_STATE_FIELDS
    system_key = models.CharField(max_length=40, blank=True, null=True)
    # The project teamspaces whose people work on items in this state: its assignees come from them, and moving an
    # item to a state none of its assignees belong to hands it over (plane.utils.deadlines.handoff). None: everyone.
    teams = models.ManyToManyField("db.ProjectTeam", blank=True, related_name="states")

    objects = StateManager()
    all_state_objects = models.Manager()
    triage_objects = TriageStateManager()

    def __str__(self):
        """Return name of the state"""
        return f"{self.name} <{self.project.name}>"

    class Meta:
        unique_together = ["name", "project", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "project"],
                condition=Q(deleted_at__isnull=True),
                name="state_unique_name_project_when_deleted_at_null",
            ),
            models.UniqueConstraint(
                fields=["project", "system_key"],
                condition=Q(deleted_at__isnull=True, system_key__isnull=False),
                name="state_unique_system_key_project_when_deleted_at_null",
            ),
        ]
        verbose_name = "State"
        verbose_name_plural = "States"
        db_table = "states"
        ordering = ("sequence",)

    def refuses_change(self, data):
        """Whether `data` would change what a built-in state can't change."""
        return bool(self.system_key) and any(
            field in data and data[field] != getattr(self, field) for field in LOCKED_STATE_FIELDS
        )

    def save(self, *args, **kwargs):
        self.slug = slugify(self.name)
        if self._state.adding:
            # Get the maximum sequence value from the database
            last_id = State.objects.filter(project=self.project).aggregate(largest=models.Max("sequence"))["largest"]
            # if last_id is not None
            if last_id is not None:
                self.sequence = last_id + 15000

        return super().save(*args, **kwargs)
