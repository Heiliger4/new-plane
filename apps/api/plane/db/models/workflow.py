"""
The project workflow: a few shared states, with the meaning given by the team and by the step.

- WorkflowStep: one step of a feature (PRD, UI design, Build, QA...), done by one or more project teamspaces. A step
  starts when the steps it comes after are done, and can send work back to earlier steps. Its states group the
  project's states by stage, for filtering.
- WorkflowTeamLabel: a teamspace's own name for one of the project's states (QA calls In Progress "Testing"). It is a
  label only; the state underneath stays the same, so filters, reports and the plan keep working.
- WorkflowStepItem: the sub-work item a feature got for one step and team, and how many times it was sent back.
"""

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .project import ProjectBaseModel


class WorkflowStep(ProjectBaseModel):
    name = models.CharField(max_length=255)
    sequence = models.FloatField(default=65535)
    teams = models.ManyToManyField("db.ProjectTeam", blank=True, related_name="workflow_steps")
    # starts when every one of these is done; none means it starts as soon as the feature gets its steps
    after = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="before")
    # the steps this one may send work back to
    send_back_to = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="+")
    send_back_needs_bug = models.BooleanField(default=False)
    # the project's states that make up this step (PRD In Progress, PRD In Review...): its group in filters.
    # A state belongs to one step at most.
    states = models.ManyToManyField("db.State", blank=True, related_name="workflow_steps")

    class Meta:
        verbose_name = "Workflow Step"
        verbose_name_plural = "Workflow Steps"
        db_table = "workflow_steps"
        ordering = ("sequence", "created_at")

    def __str__(self):
        return f"{self.name} <{self.project_id}>"


class WorkflowTeamLabel(ProjectBaseModel):
    team = models.ForeignKey("db.ProjectTeam", on_delete=models.CASCADE, related_name="workflow_labels")
    state = models.ForeignKey("db.State", on_delete=models.CASCADE, related_name="workflow_labels")
    label = models.CharField(max_length=80)

    class Meta:
        verbose_name = "Workflow Team Label"
        verbose_name_plural = "Workflow Team Labels"
        db_table = "workflow_team_labels"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["team", "state"],
                condition=Q(deleted_at__isnull=True),
                name="workflow_team_label_unique_team_state_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.team_id} {self.state_id} {self.label}"


class WorkflowStepItem(ProjectBaseModel):
    feature = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="workflow_step_items")
    step = models.ForeignKey(WorkflowStep, on_delete=models.CASCADE, related_name="items")
    issue = models.OneToOneField("db.Issue", on_delete=models.CASCADE, related_name="workflow_step_item")
    team = models.ForeignKey(
        "db.ProjectTeam", on_delete=models.SET_NULL, null=True, blank=True, related_name="workflow_step_items"
    )
    rework_count = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Workflow Step Item"
        verbose_name_plural = "Workflow Step Items"
        db_table = "workflow_step_items"
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.feature_id} {self.step_id} {self.issue_id}"
