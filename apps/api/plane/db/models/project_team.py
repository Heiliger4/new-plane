# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

# Module imports
from plane.utils.html_processor import strip_tags

from .base import BaseModel
from .project import ProjectBaseModel
from .view import get_default_display_filters, get_default_display_properties, get_default_filters


class GlobalTeam(BaseModel):
    """
    A workspace-wide team (e.g. Frontend, Backend, DBA). Projects enable global teams as project teamspaces,
    and only the global team's people can be members or the lead of those teamspaces. New workspace members
    join the default global team.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="global_teams")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    logo_props = models.JSONField(default=dict)
    is_default = models.BooleanField(default=False)
    # Key of the KPI template its people are scored with; its project teamspaces follow it
    kpi_template_key = models.CharField(max_length=64, default="development")
    # What its people may do with work items: create and edit (which includes moving them), move only (change their
    # state or order), or neither, which makes them view only. Admins can always do everything.
    can_create_work_items = models.BooleanField(default=True)
    can_move_work_items = models.BooleanField(default=True)
    # The work item permissions grid (plane.utils.permissions.work_items.PERMISSION_KEYS). Empty for a teamspace saved
    # before the grid: its two flags above are read as one. Saving a grid keeps the two flags in step with it.
    work_item_permissions = models.JSONField(null=True, blank=True, default=None)
    # Whether its people accept or decline intake work items in the projects the teamspace works on (admins always can)
    can_decide_intake = models.BooleanField(default=False)
    # Whether its people may hand work items over to another teamspace's state (admins always can)
    can_move_across_teams = models.BooleanField(default=False, db_default=False)
    # Whether its people may send work back for rework, setting its rework due date (admins always can)
    can_send_back = models.BooleanField(default=False, db_default=False)
    # Whether the teamspace appears on the dashboard; off until an admin switches it on
    appear_on_dashboard = models.BooleanField(default=False)
    # Whether everyone in it gets the evening report of the work items its people missed that day (on top of their own)
    daily_report = models.BooleanField(default=False)
    # Rate the leads of its project teamspaces; set in Settings, Directors and shared by every project. A teamspace
    # can have several directors, and one person can direct several teamspaces.
    directors = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="directing_global_teams")
    sort_order = models.FloatField(default=65535)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "name"],
                condition=Q(deleted_at__isnull=True),
                name="global_team_unique_workspace_name_when_deleted_at_null",
            )
        ]
        verbose_name = "Global Teamspace"
        verbose_name_plural = "Global Teamspaces"
        db_table = "global_teams"
        ordering = ("sort_order", "name")

    def __str__(self):
        return f"{self.name} <{self.workspace_id}>"


class GlobalTeamMember(BaseModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="global_team_members")
    team = models.ForeignKey(GlobalTeam, on_delete=models.CASCADE, related_name="team_members")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="global_team_memberships",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["team", "member"],
                condition=Q(deleted_at__isnull=True),
                name="global_team_member_unique_team_member_when_deleted_at_null",
            )
        ]
        verbose_name = "Global Teamspace Member"
        verbose_name_plural = "Global Teamspace Members"
        db_table = "global_team_members"
        ordering = ("created_at",)


class ProjectTeam(ProjectBaseModel):
    """
    A teamspace scoped to exactly one project. Its work items are the project's
    work items that are assigned to at least one of the teamspace members.
    It is one of the workspace's global teams, enabled for this project, and takes that team's name.
    """

    global_team = models.ForeignKey(
        GlobalTeam, on_delete=models.CASCADE, null=True, blank=True, related_name="project_teams"
    )
    name = models.CharField(max_length=255, verbose_name="Teamspace Name")
    description = models.TextField(verbose_name="Teamspace Description", blank=True)
    description_html = models.TextField(blank=True, default="<p></p>")
    lead = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lead_project_teams",
    )
    # A teamspace can have several leads; `lead` is the first of them, kept in step (see set_team_leads) for code that
    # reads one person
    leads = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="leading_project_teams")
    # Oversee the lead: rate them on the KPI rating dimensions. A copy of the global teamspace's directors, kept in
    # step by Settings, Directors (KPIDirectorEndpoint), so the rating code can read them here
    directors = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="directing_project_teams")
    # Key of a template in plane.utils.kpi_framework.templates; follows the global team's template
    kpi_template_key = models.CharField(max_length=64, default="development")
    logo_props = models.JSONField(default=dict)
    sort_order = models.FloatField(default=65535)

    class Meta:
        unique_together = ["name", "project", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "project"],
                condition=Q(deleted_at__isnull=True),
                name="project_team_unique_name_project_when_deleted_at_null",
            ),
            models.UniqueConstraint(
                fields=["global_team", "project"],
                condition=Q(deleted_at__isnull=True),
                name="project_team_unique_global_team_project_when_deleted_at_null",
            ),
        ]
        verbose_name = "Project Teamspace"
        verbose_name_plural = "Project Teamspaces"
        db_table = "project_teams"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.name} <{self.project_id}>"

    def save(self, *args, **kwargs):
        adding = self._state.adding
        super().save(*args, **kwargs)
        # older code sets the single lead: they are one of the leads too
        if self.lead_id:
            self.leads.add(self.lead_id)
        # a new project teamspace starts with its global teamspace's directors
        if adding and self.global_team_id:
            self.directors.set(GlobalTeam.objects.get(pk=self.global_team_id).directors.all())


class ProjectTeamMember(ProjectBaseModel):
    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="team_members")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_team_memberships",
    )

    class Meta:
        unique_together = ["team", "member", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "member"],
                condition=Q(deleted_at__isnull=True),
                name="project_team_member_unique_team_member_when_deleted_at_null",
            )
        ]
        verbose_name = "Project Teamspace Member"
        verbose_name_plural = "Project Teamspace Members"
        db_table = "project_team_members"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.team_id} {self.member_id}"


class ProjectTeamUserProperties(ProjectBaseModel):
    """Per-user display filters for the teamspace work items layouts (mirrors CycleUserProperties)."""

    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="team_user_properties")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_team_user_properties",
    )
    filters = models.JSONField(default=get_default_filters)
    display_filters = models.JSONField(default=get_default_display_filters)
    display_properties = models.JSONField(default=get_default_display_properties)
    rich_filters = models.JSONField(default=dict)

    class Meta:
        unique_together = ["team", "user", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "user"],
                condition=Q(deleted_at__isnull=True),
                name="project_team_user_properties_unique_team_user_when_deleted_at_null",
            )
        ]
        verbose_name = "Project Teamspace User Property"
        verbose_name_plural = "Project Teamspace User Properties"
        db_table = "project_team_user_properties"
        ordering = ("-created_at",)


class ProjectTeamComment(ProjectBaseModel):
    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="team_comments")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_team_comments",
    )
    comment_html = models.TextField(blank=True, default="<p></p>")
    comment_stripped = models.TextField(blank=True, default="")
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Project Teamspace Comment"
        verbose_name_plural = "Project Teamspace Comments"
        db_table = "project_team_comments"
        ordering = ("created_at",)

    def save(self, *args, **kwargs):
        self.comment_stripped = strip_tags(self.comment_html) if self.comment_html else ""
        super().save(*args, **kwargs)


class ProjectTeamActivity(ProjectBaseModel):
    """Append-only audit trail of changes made to a teamspace."""

    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="team_activities")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="project_team_activities",
    )
    verb = models.CharField(max_length=255, default="updated")
    field = models.CharField(max_length=255, null=True, blank=True)
    old_value = models.TextField(null=True, blank=True)
    new_value = models.TextField(null=True, blank=True)
    old_identifier = models.UUIDField(null=True, blank=True)
    new_identifier = models.UUIDField(null=True, blank=True)

    class Meta:
        verbose_name = "Project Teamspace Activity"
        verbose_name_plural = "Project Teamspace Activities"
        db_table = "project_team_activities"
        ordering = ("-created_at",)


class ProjectTeamView(ProjectBaseModel):
    """A saved set of filters over the teamspace work items."""

    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="team_views")
    name = models.CharField(max_length=255, verbose_name="View Name")
    description = models.TextField(blank=True)
    rich_filters = models.JSONField(default=dict)
    display_filters = models.JSONField(default=get_default_display_filters)
    display_properties = models.JSONField(default=get_default_display_properties)
    logo_props = models.JSONField(default=dict)
    owned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_team_views",
    )

    class Meta:
        verbose_name = "Project Teamspace View"
        verbose_name_plural = "Project Teamspace Views"
        db_table = "project_team_views"
        ordering = ("-created_at",)


class ProjectTeamPageAccess(models.TextChoices):
    PRIVATE = "private", "Private"
    TEAMSPACE = "teamspace", "Teamspace"
    PROJECT = "project", "Project"
    SPECIFIC_USERS = "specific_users", "Specific Users"
    PUBLIC = "public", "Public Link"


class ProjectTeamPage(ProjectBaseModel):
    team = models.ForeignKey(ProjectTeam, on_delete=models.CASCADE, related_name="team_pages")
    name = models.CharField(max_length=255, blank=True)
    description_html = models.TextField(blank=True, default="<p></p>")
    description_stripped = models.TextField(blank=True, null=True)
    access_level = models.CharField(
        max_length=32,
        choices=ProjectTeamPageAccess.choices,
        default=ProjectTeamPageAccess.TEAMSPACE,
    )
    # Only set while the page is shared through a public link; rotated on every publish.
    secret_token = models.CharField(max_length=255, blank=True, null=True, unique=True)
    # Whether the people the page is shared with may edit it or only view it; its author and admins always can edit
    shared_can_edit = models.BooleanField(default=True)
    logo_props = models.JSONField(default=dict)

    class Meta:
        verbose_name = "Project Teamspace Page"
        verbose_name_plural = "Project Teamspace Pages"
        db_table = "project_team_pages"
        ordering = ("-created_at",)

    @property
    def is_published(self):
        return self.access_level == ProjectTeamPageAccess.PUBLIC and bool(self.secret_token)

    def save(self, *args, **kwargs):
        self.description_stripped = strip_tags(self.description_html) if self.description_html else None
        super().save(*args, **kwargs)


class ProjectTeamPageMember(ProjectBaseModel):
    page = models.ForeignKey(ProjectTeamPage, on_delete=models.CASCADE, related_name="page_members")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_team_page_shares",
    )

    class Meta:
        unique_together = ["page", "user", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["page", "user"],
                condition=Q(deleted_at__isnull=True),
                name="project_team_page_member_unique_page_user_when_deleted_at_null",
            )
        ]
        verbose_name = "Project Teamspace Page Member"
        verbose_name_plural = "Project Teamspace Page Members"
        db_table = "project_team_page_members"
        ordering = ("-created_at",)
