# Python imports
import io
import time
import uuid
from datetime import datetime, timedelta

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

# Third party imports
from crum import impersonate

# Module imports
from plane.app.views.performance.workspace import AWARD_IMAGE_ENTITY_TYPE
from plane.app.views.project_team.helpers import record_team_activity
from plane.db.models import (
    DEFAULT_STATES,
    AwardImage,
    CodeReviewLog,
    DeveloperPointLedger,
    DeveloperPointRule,
    Cycle,
    CycleIssue,
    Estimate,
    EstimatePoint,
    FileAsset,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    IssueLink,
    IssueRelation,
    IssueTimeTracking,
    IssueType,
    IssueView,
    KPIDefinition,
    KPIEvaluation,
    KPIPerformanceLevel,
    KPIReward,
    Label,
    Module,
    ModuleIssue,
    ModuleMember,
    Page,
    Profile,
    Project,
    ProjectMember,
    ProjectPage,
    ProjectRelease,
    ProjectReleaseIssue,
    ProjectReleaseLabel,
    GlobalTeam,
    GlobalTeamMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    StateTimerConfig,
    User,
    Workspace,
    WorkspaceMember,
    WorkspacePerformanceSetting,
)
from plane.db.models.issue_type import ProjectIssueType
from plane.license.models import Instance, InstanceAdmin
from plane.db.models.state import StateGroup
from plane.settings.storage import S3Storage
from plane.utils.global_teams import ensure_standard_global_teams, place_in_global_team
from plane.utils.performance.points import (
    allocate_code_review_points,
    allocate_completion_points,
    raise_underperformance_flags,
)
from plane.utils.performance.scoring import evaluate_developer, month_bounds
from plane.utils.user_audit import get_password_policy_error

from seed.data import eaglelion as data
from seed.lib.credentials import Credentials
from seed.lib.profile_pictures import PortraitPicker, give_picture, has_generated_or_no_avatar
from seed.lib.images import gradient_cover_png, medal_png


class Command(BaseCommand):
    help = (
        "Seed the Eaglelion System Groups organization: four workspaces, three projects and a fully "
        "populated Netflix project. Safe to run repeatedly; existing records are never duplicated or overwritten."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            help=(
                "Password for newly created seed users. Without it, each new user gets its own password. Either way "
                "it is written to seed/credentials.md (local only). Existing users are never changed."
            ),
        )

    def handle(self, *args, **options):
        self.password = options.get("password")
        if self.password:
            policy_error = get_password_policy_error(self.password)
            if policy_error:
                raise CommandError(policy_error)
        self.stats = {}
        # Dates are relative to the Monday of the current week; they only matter for records created now.
        today = timezone.localdate()
        self.anchor = today - timedelta(days=today.weekday())

        self.credentials = Credentials()
        try:
            self.seed_everything(options)
        finally:
            self.credentials.save()

    def seed_everything(self, options):
        with transaction.atomic():
            self.users = self.seed_users()
            owner = self.users[data.OWNER]
            # created_by / updated_by come from the "current user", exactly as in a real request
            with impersonate(owner):
                self.seed_organization(owner)
                workspaces = self.seed_workspaces(owner)
                workspace = workspaces[data.PROJECT_WORKSPACE]
                self.seed_workspace_members(workspace)
                for spec in data.EMPTY_PROJECTS:
                    self.seed_project(workspace, spec, owner, lead=None)
                netflix = self.seed_project(
                    workspace, data.NETFLIX, owner, lead=self.users[data.NETFLIX_LEAD], full=True
                )
                self.seed_netflix(workspace, netflix)

        # Object storage is outside the database transaction, so images are uploaded once the rows exist.
        if not options.get("skip_profile_images"):
            self.seed_profile_images(self.users.values())
            self.seed_award_images(workspaces[data.PROJECT_WORKSPACE])

        for name, (created, existing) in self.stats.items():
            self.stdout.write(f"  {name:<22} created {created:>3}  existing {existing:>3}")
        self.stdout.write(self.style.SUCCESS("Eaglelion seed complete."))

    # ------------------------------------------------------------------ helpers
    def track(self, name, created):
        created_count, existing_count = self.stats.get(name, (0, 0))
        self.stats[name] = (created_count + int(created), existing_count + int(not created))

    def get_or_create(self, model, defaults=None, **lookup):
        obj, created = model.objects.get_or_create(defaults=defaults or {}, **lookup)
        self.track(model.__name__, created)
        return obj, created

    def day(self, offset):
        return None if offset is None else self.anchor + timedelta(days=offset)

    def moment(self, offset, end_of_day=False):
        value = datetime.combine(self.day(offset), datetime.max.time() if end_of_day else datetime.min.time())
        return timezone.make_aware(value.replace(microsecond=0))

    # ------------------------------------------------------------------ users
    def seed_users(self):
        users = {}
        for first_name, last_name, title, _ in data.USERS:
            email = data.user_email(first_name, last_name)
            user = User.objects.filter(email=email).first()
            created = user is None
            if created:
                user = User(
                    email=email,
                    username=uuid.uuid4().hex,
                    first_name=first_name,
                    last_name=last_name,
                    display_name=f"{first_name}.{last_name}".lower(),
                    is_active=True,
                )
                # the password from seed/credentials.md when the account was seeded before, else a new one
                password = self.credentials.password(email, f"{first_name} {last_name}", data.PROJECT_WORKSPACE, title)
                if self.password:
                    password = self.credentials.accounts[email]["Password"] = self.password
                # Checked against the password policy in handle() (or made to meet it), before anything is created
                # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
                user.set_password(password)
                # a temporary password: changed at the first sign-in, as for an account an admin creates
                user.is_password_change_required = True
            # Every seeded member is verified through the app's own flag
            user.is_email_verified = True
            user.save()
            self.track("User", created)

            profile, _ = Profile.objects.get_or_create(user=user)
            if not profile.role:
                profile.role = title
            if not profile.is_onboarded:
                profile.is_onboarded = True
                profile.onboarding_step = {
                    "profile_complete": True,
                    "workspace_create": True,
                    "workspace_invite": True,
                    "workspace_join": True,
                }
            profile.save()
            users[data.user_key(first_name)] = user
        return users

    def seed_profile_images(self, users):
        """Give each seed user a portrait photo (replacing a generated picture) and a cover image."""
        storage = None
        picker = PortraitPicker()
        for user in users:
            needs_face = has_generated_or_no_avatar(user) and not (
                user.avatar_asset_id and (user.avatar_asset.attributes or {}).get("name") == "portrait.jpg"
            )
            needs_cover = not user.cover_image_asset_id and not user.cover_image
            if not needs_face and not needs_cover:
                self.track("Profile image", False)
                continue
            if storage is None:
                storage = S3Storage()
            if needs_face and not give_picture(user, storage, picker.pick(user)):
                self.stderr.write(
                    self.style.WARNING(f"  Could not upload the avatar for {user.email}; skipping profile images.")
                )
                return
            if needs_cover:
                content = gradient_cover_png(user.email)
                asset_key = f"user-{uuid.uuid4().hex}-cover.png"
                if not self.upload_png(storage, content, asset_key):
                    self.stderr.write(
                        self.style.WARNING(f"  Could not upload the cover for {user.email}; skipping profile images.")
                    )
                    return
                asset = FileAsset.objects.create(
                    attributes={"name": "cover.png", "type": "image/png", "size": len(content)},
                    asset=asset_key,
                    size=len(content),
                    user=user,
                    created_by=user,
                    entity_type=FileAsset.EntityTypeContext.USER_COVER,
                    is_uploaded=True,
                )
                user.cover_image_asset = asset
                user.save(update_fields=["cover_image_asset"])
            self.track("Profile image", True)

    def upload_png(self, storage, content, asset_key):
        try:
            return storage.upload_file(io.BytesIO(content), asset_key, content_type="image/png")
        except Exception:  # unreachable storage must not fail an otherwise complete seed
            return False

    def seed_award_images(self, workspace):
        """Floating award pictures for the Employee of the Month spotlight."""
        existing = set(AwardImage.objects.filter(workspace=workspace).values_list("title", flat=True))
        storage = None
        for order, (title, colour) in enumerate(data.AWARDS):
            if title in existing:
                self.track("AwardImage", False)
                continue
            storage = storage or S3Storage()
            content = medal_png(colour)
            filename = f"{title.lower().replace(' ', '-')}.png"
            asset_key = f"{workspace.id}/{uuid.uuid4().hex}-{filename}"
            if not self.upload_png(storage, content, asset_key):
                self.stderr.write(self.style.WARNING("  Could not upload award pictures; skipping them."))
                return
            with impersonate(self.users[data.OWNER]):
                image = AwardImage.objects.create(workspace=workspace, title=title, display_order=order, is_active=True)
                image.asset = FileAsset.objects.create(
                    attributes={"name": filename, "type": "image/png", "size": len(content)},
                    asset=asset_key,
                    size=len(content),
                    workspace=workspace,
                    entity_type=AWARD_IMAGE_ENTITY_TYPE,
                    entity_identifier=str(image.id),
                    is_uploaded=True,
                )
                image.save(update_fields=["asset"])
            self.track("AwardImage", True)

    # ------------------------------------------------------------------ organization
    def seed_organization(self, owner):
        """The organization is the instance (Super Admin); every workspace lives under it."""
        instance = Instance.objects.first()
        if instance is None:
            self.stdout.write(
                self.style.WARNING("No instance registered yet; run register_instance to name the organization.")
            )
            return
        if instance.instance_name != data.ORGANIZATION_NAME:
            instance.instance_name = data.ORGANIZATION_NAME
            instance.save(update_fields=["instance_name", "updated_at"])
        # Only bootstrap a Super Admin; never add admins to an instance that already has one.
        if not InstanceAdmin.objects.filter(instance=instance).exists():
            InstanceAdmin.objects.create(instance=instance, user=owner, role=20, is_verified=True)
            self.track("InstanceAdmin", True)

    # ------------------------------------------------------------------ workspaces
    def seed_workspaces(self, owner):
        workspaces = {}
        for spec in data.WORKSPACES:
            workspace, _ = self.get_or_create(
                Workspace,
                slug=spec["slug"],
                defaults={"name": spec["name"], "owner": owner, "organization_size": spec["organization_size"]},
            )
            self.get_or_create(WorkspaceMember, workspace=workspace, member=owner, defaults={"role": 20})
            # the standard teamspaces, with the owner in one, as when a workspace is created in the app
            place_in_global_team(workspace.id, [owner.id])
            workspaces[spec["slug"]] = workspace
        return workspaces

    def seed_workspace_members(self, workspace):
        for first_name, _, _, role in data.USERS:
            user = self.users[data.user_key(first_name)]
            self.get_or_create(WorkspaceMember, workspace=workspace, member=user, defaults={"role": role})
            profile = Profile.objects.get(user=user)
            if profile.last_workspace_id is None:
                profile.last_workspace_id = workspace.id
                profile.save(update_fields=["last_workspace_id", "updated_at"])

    # ------------------------------------------------------------------ projects
    def seed_project(self, workspace, spec, owner, lead, full=False):
        """Create a project the way ProjectViewSet.create does: creator as admin plus the default states."""
        defaults = {
            "name": spec["name"],
            "description": spec["description"],
            "project_lead": lead,
            "network": 2,
            "logo_props": spec.get("logo_props", {}),
        }
        if full:
            defaults.update(
                module_view=True,
                cycle_view=True,
                issue_views_view=True,
                page_view=True,
                teamspace_view=True,
                release_view=True,
                is_time_tracking_enabled=True,
            )
        project, created = self.get_or_create(
            Project, workspace=workspace, identifier=spec["identifier"], defaults=defaults
        )
        self.get_or_create(ProjectMember, project=project, member=owner, defaults={"role": 20})
        if lead and lead != owner:
            self.get_or_create(ProjectMember, project=project, member=lead, defaults={"role": 20})
        if created:
            for state in DEFAULT_STATES:
                self.get_or_create(
                    State,
                    project=project,
                    name=state["name"],
                    defaults={
                        "color": state["color"],
                        "sequence": state["sequence"],
                        "group": state["group"],
                        "default": state.get("default", False),
                    },
                )
        return project

    # ------------------------------------------------------------------ Netflix
    def seed_netflix(self, workspace, project):
        u = self.users
        for key in data.NETFLIX_ADMINS:
            self.get_or_create(ProjectMember, project=project, member=u[key], defaults={"role": 20})
        for key in data.NETFLIX_MEMBERS:
            self.get_or_create(ProjectMember, project=project, member=u[key], defaults={"role": 15})
        member_ids = set(
            ProjectMember.objects.filter(project=project, is_active=True).values_list("member_id", flat=True)
        )

        def members(keys):
            users = [u[key] for key in keys]
            missing = [user.email for user in users if user.id not in member_ids]
            if missing:
                raise CommandError(f"Seed data references non-members of {project.name}: {missing}")
            return users

        states = self.seed_states(project)
        labels = self.seed_labels(project)
        issue_types = self.seed_issue_types(workspace, project)
        points = self.seed_estimate(project)
        self.seed_teamspaces(project, members)
        modules = self.seed_modules(project, members)
        cycles = self.seed_cycles(project)
        issues = self.seed_issues(project, states, labels, issue_types, points, modules, cycles, members)
        self.seed_relations(project, issues)
        self.seed_comments_and_links(project, issues, members)
        self.seed_releases(project, issues, labels, members)
        self.seed_views_and_pages(project, labels)
        self.seed_performance(workspace, project, states, issues)

    def seed_states(self, project):
        for state in data.EXTRA_STATES:
            self.get_or_create(
                State,
                project=project,
                name=state["name"],
                defaults={"color": state["color"], "group": state["group"], "sequence": state["sequence"]},
            )
        return {state.name: state for state in State.objects.filter(project=project)}

    def seed_labels(self, project):
        labels = {}
        for index, (name, color, description) in enumerate(data.LABELS):
            label, _ = self.get_or_create(
                Label,
                project=project,
                name=name,
                defaults={"color": color, "description": description, "sort_order": 10000 * (index + 1)},
            )
            labels[name] = label
        return labels

    def seed_issue_types(self, workspace, project):
        issue_types = {}
        for level, (name, description, is_default) in enumerate(data.WORK_ITEM_TYPES):
            issue_type, _ = self.get_or_create(
                IssueType,
                workspace=workspace,
                name=name,
                defaults={"description": description, "is_default": is_default},
            )
            self.get_or_create(
                ProjectIssueType,
                project=project,
                issue_type=issue_type,
                defaults={"level": level, "is_default": is_default},
            )
            issue_types[name] = issue_type
        return issue_types

    def seed_estimate(self, project):
        estimate, _ = self.get_or_create(
            Estimate,
            project=project,
            name=data.ESTIMATE["name"],
            defaults={"type": data.ESTIMATE["type"], "last_used": True},
        )
        points = {}
        for key, value in enumerate(data.ESTIMATE["points"], start=1):
            point, _ = self.get_or_create(
                EstimatePoint, estimate=estimate, key=key, defaults={"value": value, "project": project}
            )
            points[point.value] = point
        if project.estimate_id is None:
            project.estimate = estimate
            project.save(update_fields=["estimate", "updated_at"])
        return points

    def seed_global_teams(self, workspace):
        """The standard teamspaces, with every seeded person in exactly the team the seed gives them."""
        ensure_standard_global_teams(workspace.id)
        # earlier versions of this seed made project-only teamspaces; retire them (soft delete)
        ProjectTeam.objects.filter(workspace=workspace, name__in=data.LEGACY_TEAMSPACES).delete()
        GlobalTeam.objects.filter(workspace=workspace, name__in=data.LEGACY_TEAMSPACES).delete()
        teams = {}
        for name, keys in data.GLOBAL_TEAMS.items():
            team = GlobalTeam.objects.get(workspace=workspace, name=name)
            teams[name] = team
            for key in keys:
                user = self.users[key]
                GlobalTeamMember.objects.filter(workspace=workspace, member=user).exclude(team=team).delete(soft=False)
                self.get_or_create(GlobalTeamMember, team=team, member=user, defaults={"workspace": workspace})
        return teams

    def seed_teamspaces(self, project, members):
        global_teams = self.seed_global_teams(project.workspace)
        for index, (name, lead_key, member_keys) in enumerate(data.TEAMSPACES):
            lead, *_ = members([lead_key])
            global_team = global_teams[name]
            team, created = self.get_or_create(
                ProjectTeam,
                project=project,
                global_team=global_team,
                defaults={
                    "name": name,
                    "lead": lead,
                    "description": global_team.description,
                    "description_html": f"<p>{global_team.description}</p>",
                    "sort_order": 10000 * (index + 1),
                },
            )
            if created:
                record_team_activity(team, self.users[data.OWNER], "created", field="teamspace", new_value=name)
            for user in members(member_keys):
                self.get_or_create(ProjectTeamMember, team=team, member=user, defaults={"project": project})

    def seed_modules(self, project, members):
        modules = {}
        for index, (key, name, lead_key, member_keys, status, start, target, description) in enumerate(data.MODULES):
            lead, *_ = members([lead_key])
            module, _ = self.get_or_create(
                Module,
                project=project,
                name=name,
                defaults={
                    "description": description,
                    "description_html": f"<p>{description}</p>",
                    "status": status,
                    "lead": lead,
                    "start_date": self.day(start),
                    "target_date": self.day(target),
                    "sort_order": 10000 * (index + 1),
                },
            )
            for user in members(member_keys):
                self.get_or_create(ModuleMember, module=module, member=user, defaults={"project": project})
            modules[key] = module
        return modules

    def seed_cycles(self, project):
        cycles = {}
        for index, (key, name, start, end, description) in enumerate(data.CYCLES):
            cycle, _ = self.get_or_create(
                Cycle,
                project=project,
                name=name,
                defaults={
                    "description": description,
                    "start_date": self.moment(start),
                    "end_date": self.moment(end, end_of_day=True),
                    "owned_by": self.users[data.NETFLIX_LEAD],
                    "sort_order": 10000 * (index + 1),
                },
            )
            cycles[key] = cycle
        return cycles

    def seed_issues(self, project, states, labels, issue_types, points, modules, cycles, members):
        issues = {}
        cycle_ends = {key: end for key, _, _, end, _ in data.CYCLES}
        for item in data.WORK_ITEMS:
            (key, title, module_key, type_name, state_name, priority, point, assignee_keys, label_names,
             cycle_key, start, due, parent_key, context, criteria) = item  # fmt: skip
            description_html = (
                f"<p>{context}</p><h3>Acceptance criteria</h3><ul>"
                + "".join(f"<li><p>{criterion}</p></li>" for criterion in criteria)
                + "</ul>"
            )
            issue, created = self.get_or_create(
                Issue,
                project=project,
                external_source=data.SEED_SOURCE,
                external_id=key,
                defaults={
                    "name": title,
                    "description_html": description_html,
                    "state": states[state_name],
                    "priority": priority,
                    "estimate_point": points[point],
                    "type": issue_types[type_name],
                    "start_date": self.day(start),
                    "target_date": self.day(due),
                    # parents are listed before their children in the dataset
                    "parent": issues.get(parent_key),
                },
            )
            if created:
                IssueActivity.objects.create(
                    issue=issue,
                    project=project,
                    workspace_id=project.workspace_id,
                    comment="created the work item",
                    verb="created",
                    actor=self.users[data.OWNER],
                    epoch=time.time(),
                )
                # Completed work was finished inside its sprint, not at seed time.
                if issue.completed_at and cycle_key:
                    finished = self.moment(min(due, cycle_ends[cycle_key]), end_of_day=True)
                    Issue.objects.filter(pk=issue.pk).update(completed_at=finished)
            for user in members(assignee_keys):
                self.get_or_create(IssueAssignee, issue=issue, assignee=user, defaults={"project": project})
            for name in label_names:
                self.get_or_create(IssueLabel, issue=issue, label=labels[name], defaults={"project": project})
            self.get_or_create(ModuleIssue, issue=issue, module=modules[module_key], defaults={"project": project})
            if cycle_key:
                self.get_or_create(CycleIssue, issue=issue, defaults={"cycle": cycles[cycle_key], "project": project})
            issues[key] = issue
        return issues

    def seed_relations(self, project, issues):
        for issue_key, related_key, relation_type in data.RELATIONS:
            self.get_or_create(
                IssueRelation,
                issue=issues[issue_key],
                related_issue=issues[related_key],
                defaults={"relation_type": relation_type, "project": project},
            )

    def seed_comments_and_links(self, project, issues, members):
        for issue_key, author_key, text in data.COMMENTS:
            author, *_ = members([author_key])
            self.get_or_create(
                IssueComment,
                issue=issues[issue_key],
                actor=author,
                comment_html=f"<p>{text}</p>",
                defaults={"project": project},
            )
        for issue_key, title, url in data.LINKS:
            self.get_or_create(
                IssueLink, issue=issues[issue_key], url=url, defaults={"title": title, "project": project}
            )

    def seed_releases(self, project, issues, labels, members):
        for index, (name, status, tag, target, lead_key, issue_keys, label_names, description) in enumerate(
            data.RELEASES
        ):
            lead, *_ = members([lead_key])
            released = status == ProjectRelease.Status.RELEASED
            release, _ = self.get_or_create(
                ProjectRelease,
                project=project,
                name=name,
                defaults={
                    "status": status,
                    "tag": tag,
                    "lead": lead,
                    "target_date": self.day(target),
                    "actual_date": self.day(target) if released else None,
                    "description_html": f"<p>{description}</p>",
                    "sort_order": 10000 * (index + 1),
                },
            )
            for key in issue_keys:
                self.get_or_create(
                    ProjectReleaseIssue, release=release, issue=issues[key], defaults={"project": project}
                )
            for name in label_names:
                self.get_or_create(
                    ProjectReleaseLabel, release=release, label=labels[name], defaults={"project": project}
                )

    def seed_views_and_pages(self, project, labels):
        owner = self.users[data.NETFLIX_LEAD]
        for index, (name, description, filter_key, value) in enumerate(data.VIEWS):
            if filter_key == "label_id__in":
                value = str(labels[value].id)
            self.get_or_create(
                IssueView,
                project=project,
                name=name,
                defaults={
                    "workspace": project.workspace,
                    "description": description,
                    "query": {},
                    "rich_filters": {filter_key: value},
                    "owned_by": owner,
                    "access": 1,
                    "sort_order": 10000 * (index + 1),
                },
            )
        for name, html in data.PAGES:
            page = Page.objects.filter(workspace=project.workspace, project_pages__project=project, name=name).first()
            created = page is None
            if created:
                page = Page.objects.create(
                    workspace=project.workspace,
                    name=name,
                    description_html=html,
                    owned_by=owner,
                    access=0,
                )
                ProjectPage.objects.create(workspace=project.workspace, project=project, page=page)
            self.track("Page", created)

    # ------------------------------------------------------------------ performance
    def seed_performance(self, workspace, project, states, issues):
        """
        KPIs, point rules, state timers, tracked time and code reviews for the Netflix project, then the
        same scoring the app runs when work completes, so the leaderboard and Employee of the Month have data.
        """
        self.get_or_create(WorkspacePerformanceSetting, workspace=workspace)

        for order, (code, name, metric, target, description, levels) in enumerate(data.KPIS):
            kpi, created = self.get_or_create(
                KPIDefinition,
                workspace=workspace,
                code=code,
                defaults={
                    "name": name,
                    "metric_type": metric,
                    "target_value": target,
                    "description": description,
                    "sort_order": 10000 * (order + 1),
                },
            )
            if not created:
                continue
            for level_name, min_score, max_score, colour, is_under, rewards in levels:
                level = KPIPerformanceLevel.objects.create(
                    workspace=workspace,
                    kpi=kpi,
                    name=level_name,
                    min_score=min_score,
                    max_score=max_score,
                    color_hex=colour,
                    is_underperformance=is_under,
                )
                for reward_type, reward_value in rewards:
                    KPIReward.objects.create(
                        workspace=workspace, performance_level=level, reward_type=reward_type, reward_value=reward_value
                    )

        for name, trigger, points, threshold in data.POINT_RULES:
            self.get_or_create(
                DeveloperPointRule,
                workspace=workspace,
                trigger_event=trigger,
                name=name,
                defaults={"points_delta": points, "threshold": threshold},
            )

        for state_name, flag in ((data.TIMER_START_STATE, "is_timer_start"), (data.TIMER_STOP_STATE, "is_timer_stop")):
            self.get_or_create(StateTimerConfig, state=states[state_name], defaults={"project": project, flag: True})

        completed = [
            issue
            for issue in Issue.objects.filter(pk__in=[issue.pk for issue in issues.values()]).select_related("state")
            if issue.state.group == StateGroup.COMPLETED.value and issue.completed_at
        ]
        member_ids = [user.id for key, user in self.users.items() if key in data.NETFLIX_MEMBERS]
        for index, issue in enumerate(sorted(completed, key=lambda item: item.external_id)):
            self.seed_time_tracking(project, issue, index)
            self.seed_code_review(project, issue, index, member_ids)
            self.backdate_points(allocate_completion_points(issue), issue.completed_at)

        # Evaluate each developer once for every month they completed work in; evaluations are
        # append-only snapshots, so reruns skip months that already have one.
        developer_months = {
            (developer_id, month_bounds(completed_at.date())[0])
            for developer_id, completed_at in IssueAssignee.objects.filter(issue__in=completed).values_list(
                "assignee_id", "issue__completed_at"
            )
        }
        evaluations = []
        for developer_id, month in sorted(developer_months, key=str):
            existing = KPIEvaluation.objects.filter(workspace=workspace, developer_id=developer_id, period_start=month)
            if existing.exists():
                self.track("KPIEvaluation", False)
                continue
            created = evaluate_developer(workspace.id, developer_id, month)
            evaluations.extend(created)
            for _ in created:
                self.track("KPIEvaluation", True)
        raise_underperformance_flags(evaluations)

    def seed_time_tracking(self, project, issue, index):
        try:
            points = int(issue.estimate_point.value) if issue.estimate_point else 2
        except ValueError:
            points = 2
        target_seconds = points * data.HOURS_PER_POINT * 3600
        effective = int(target_seconds * data.TIME_FACTORS[index % len(data.TIME_FACTORS)])
        start = issue.completed_at - timedelta(seconds=effective)
        tracking = IssueTimeTracking.objects.filter(issue=issue).first()
        if tracking is None:
            IssueTimeTracking.objects.create(
                issue=issue,
                project=project,
                workspace_id=project.workspace_id,
                auto_start_time=start,
                auto_stop_time=issue.completed_at,
                automatic_duration_seconds=effective,
                target_duration_seconds=target_seconds,
            )
            self.track("IssueTimeTracking", True)
        elif tracking.automatic_duration_seconds == 0 and tracking.manual_duration_seconds is None:
            # the state signal opened an empty timer when the item was created as Done; record the real time
            tracking.auto_start_time = start
            tracking.auto_stop_time = issue.completed_at
            tracking.automatic_duration_seconds = effective
            tracking.target_duration_seconds = tracking.target_duration_seconds or target_seconds
            tracking.is_timer_running = False
            tracking.save()
            self.track("IssueTimeTracking", True)
        else:
            self.track("IssueTimeTracking", False)

    def seed_code_review(self, project, issue, index, member_ids):
        assignees = set(IssueAssignee.objects.filter(issue=issue).values_list("assignee_id", flat=True))
        candidates = [member_id for member_id in member_ids if member_id not in assignees]
        if not candidates:
            return
        review, created = self.get_or_create(
            CodeReviewLog,
            issue=issue,
            defaults={
                "project": project,
                "reviewer_id": candidates[(index * 5) % len(candidates)],
                "lead_or_director": self.users[data.NETFLIX_LEAD],
                "pull_request_url": f"https://git.eaglelionsystems.com/netflix/app/pulls/{1200 + index}",
                "comments_count": (index * 3) % 7 + 1,
                "approval_status": CodeReviewLog.ApprovalStatus.APPROVED,
                "review_duration_seconds": (index % 4 + 1) * 1800,
                "quality_score": 70 + (index * 7) % 30,
                "reviewed_at": issue.completed_at - timedelta(hours=2),
            },
        )
        if created:
            self.backdate_points(allocate_code_review_points(review), review.reviewed_at)

    def backdate_points(self, entries, moment):
        """Points count towards the month they were earned in, not the month the seed ran."""
        DeveloperPointLedger.objects.filter(pk__in=[entry.pk for entry in entries]).update(created_at=moment)
        for _ in entries:
            self.track("DeveloperPointLedger", True)
