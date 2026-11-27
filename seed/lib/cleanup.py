"""
Remove what the seeds put in a database, so it can go to production with only real data in it (seed_cleanup).

Only what a seed provably made is removed, found by the marks the seeds leave:
- workspaces: a slug a seed creates, and nothing in it that a seed didn't make (every member a seed account or
  bot, every work item and page marked by a seed or made by the starter bot, every project a seed's own). A seed
  slug with anything else in it is kept, and only the marked seed rows inside it go.
- starter projects: the project a new workspace gets (made by its WORKSPACE_SEED bot), while nobody has worked in it.
- scenario samples (seed_project_scenarios) and activity log entries from the seeds (seed_activity_log's samples,
  and what the app logged about the demo seed's API calls), wherever they are.
- pictures: the portraits, drawn faces and covers a seed gave to people who stay (stored as user-...-<name>).
- accounts: every seed account (the demo ones and seed_eaglelion's), with its sign-in details in seed/credentials.md;
  never the owner's account, one that owns a workspace that stays, or the last instance admin. The starter bots go
  once nothing they made is left. Nothing here reads or writes Vault.

Records are deleted for good (hard delete); their dependent rows cascade with them. Files in object storage are
removed afterwards, best effort: a storage failure is reported and never undoes the database cleanup.
"""

# Python imports
from collections import Counter
from dataclasses import dataclass, field

# Django imports
from django.contrib.auth.hashers import make_password
from django.db import DEFAULT_DB_ALIAS, models, transaction
from django.db.models import Q
from django.db.models.deletion import Collector

# Module imports
from plane.db.models import (
    DelayCase,
    DelayDecision,
    WorkItemDeadline,
    BotTypeEnum,
    Cycle,
    DraftIssue,
    FileAsset,
    Issue,
    IssueActivity,
    IssueComment,
    IssueView,
    Module,
    Page,
    Profile,
    Project,
    ProjectPage,
    ProjectRelease,
    User,
    Workspace,
    WorkspaceActivityLog,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from plane.license.models import InstanceAdmin
from seed.data import demo_workspaces as demo
from seed.data import eaglelion
from seed.lib import credentials
from seed.lib.credentials import Credentials
from seed.lib.profile_pictures import GENERATED_NAMES
from seed.management.commands.seed_activity_log import SAMPLE_AGENT
from seed.management.commands.seed_project_scenarios import SAMPLE, SOURCE as SCENARIO_SOURCE
from seed.management.commands.seed_project_scenarios import Command as ScenarioCommand

# what people work on: an account is never deleted while that would take any of it along
WORK_MODELS = (Workspace, Project, Issue, Page, Cycle, Module, IssueComment, IssueView, ProjectRelease, DraftIssue)

CATEGORIES = ("workspaces", "starter", "scenarios", "activity", "deadlines", "pictures", "accounts")

# the external_source every seed puts on what it makes
SEED_SOURCES = (eaglelion.SEED_SOURCE, demo.SOURCE, SCENARIO_SOURCE)
SAMPLE_AGENT_PREFIX = SAMPLE_AGENT.split(" (")[0]
SEED_PICTURE_NAMES = GENERATED_NAMES | {"cover.png"}

EAGLELION_EMAILS = {eaglelion.user_email(first, last) for first, last, *_ in eaglelion.USERS}
OWNER_EMAILS = {
    demo.OWNER_EMAIL,
    *(
        eaglelion.user_email(first, last)
        for first, last, *_ in eaglelion.USERS
        if eaglelion.user_key(first) == eaglelion.OWNER
    ),
}

# what the seeds can't mark, or decide on purpose: shown with every run
NOT_REMOVED = (
    "create_dummy_data: its random work items carry no mark, so they can't be told apart from real ones; remove "
    "that workspace in the app (Settings, Workspace, Delete) if you made one.",
    "seed_eaglelion's organization name and first Super Admin (the instance settings): change them in Super Admin.",
    "Inside a seed workspace that is kept: its seed departments, roles, KPIs, award images and settings (they "
    "can't be told apart from ones made by hand).",
)


@dataclass
class SeedWorkspace:
    slug: str
    projects: set = field(default_factory=set)  # project identifiers
    pages: set = field(default_factory=set)  # page names


def seed_workspaces():
    """Every workspace a seed creates, with the projects and pages it puts there."""
    found = {}
    for spec in eaglelion.WORKSPACES:
        found[spec["slug"]] = SeedWorkspace(spec["slug"])
    main = found[eaglelion.PROJECT_WORKSPACE]
    main.projects |= {eaglelion.NETFLIX["identifier"], *(spec["identifier"] for spec in eaglelion.EMPTY_PROJECTS)}
    main.pages |= {name for name, _ in eaglelion.PAGES}
    for spec in (demo.EAGLELION, demo.STAR_PAY):
        workspace = found.setdefault(spec["slug"], SeedWorkspace(spec["slug"]))
        for project in spec["projects"]:
            workspace.projects.add(project["identifier"])
            workspace.pages |= {name for name, *_ in project["pages"]}
    return found


def is_seed_email(email):
    email = (email or "").lower()
    return email in EAGLELION_EMAILS or email in OWNER_EMAILS or email.endswith(f"@{demo.DEMO_DOMAIN}")


def rows(model):
    """Every row, soft-deleted ones included: a cleanup must leave nothing behind."""
    return model._base_manager.all()


@dataclass
class Result:
    removed: Counter = field(default_factory=Counter)  # category -> rows removed, cascades included
    items: dict = field(default_factory=lambda: {category: [] for category in CATEGORIES})  # what was removed
    kept: list = field(default_factory=list)  # (what, why)
    files: list = field(default_factory=list)  # storage keys of removed files
    storage_errors: list = field(default_factory=list)
    credentials: str = ""  # what happened to seed/credentials.md


class Cleanup:
    def __init__(self, only=None):
        self.only = set(only or CATEGORIES)
        self.result = Result()
        self.bots = set(
            rows(User).filter(is_bot=True, bot_type=BotTypeEnum.WORKSPACE_SEED).values_list("id", flat=True)
        )
        self.removed_workspaces = set()
        self.removed_accounts = set()

    # ---------------------------------------------------------------------------------------------- running
    def run(self, dry_run=True):
        """Remove everything (or, for a dry run, work it all out and roll back), then the stored files."""
        with transaction.atomic():
            for category in CATEGORIES:
                if category in self.only:
                    getattr(self, f"clean_{category}")()
            if dry_run:
                transaction.set_rollback(True)
        if not dry_run:
            self.delete_files()
            if "accounts" in self.only:
                self.forget_credentials()
        return self.result

    def forget_credentials(self):
        """seed/credentials.md without the accounts that are gone; the file goes when none is left."""
        store = Credentials()
        known = set(store.accounts)
        # accounts still here that can sign in (the owner's, when a seed made it); the others' rows are useless now
        remaining = {
            email
            for email in known
            if any(user.has_usable_password() for user in rows(User).filter(email__iexact=email, is_active=True))
        }
        if not remaining:
            self.result.credentials = "removed" if credentials.remove() else ""
            return
        if remaining != known:
            store.accounts = {email: row for email, row in store.accounts.items() if email in remaining}
            store.changed = True
            store.save()
        self.result.credentials = f"kept for {', '.join(sorted(remaining))} (still here)"

    def delete(self, category, queryset, label=None):
        """Hard-delete `queryset`, counting every row that goes with it."""
        count, _ = queryset.delete()
        self.result.removed[category] += count
        if label:
            self.result.items[category].append(label)
        return count

    def note_files(self, query):
        self.result.files += [key for key in rows(FileAsset).filter(query).values_list("asset", flat=True) if key]

    def delete_files(self):
        if not self.result.files:
            return
        try:
            from plane.settings.storage import S3Storage

            storage = S3Storage()
            for start in range(0, len(self.result.files), 1000):
                if not storage.delete_files(self.result.files[start : start + 1000]):
                    self.result.storage_errors.append(f"storage refused files {start + 1}-{start + 1000}")
        except Exception as error:  # storage is optional: the database is already clean
            self.result.storage_errors.append(str(error))

    # ------------------------------------------------------------------------------------------- what's real
    def foreign_in_workspace(self, workspace, spec):
        """What in a seed workspace wasn't made by a seed (empty when the whole workspace is seed data)."""
        found = []
        members = rows(WorkspaceMember).filter(workspace=workspace).select_related("member")
        people = [m.member.email for m in members if m.member_id not in self.bots and not is_seed_email(m.member.email)]
        if people:
            found.append(f"{len(people)} members who aren't seed accounts")
        invited = [
            i.email for i in rows(WorkspaceMemberInvite).filter(workspace=workspace) if not is_seed_email(i.email)
        ]
        if invited:
            found.append(f"{len(invited)} invitations to people who aren't seed accounts")
        projects = (
            rows(Project)
            .filter(workspace=workspace)
            .exclude(identifier__in=spec.projects)
            .exclude(created_by_id__in=self.bots)
        )
        if projects.exists():
            found.append(f"{projects.count()} projects no seed made")
        issues = self.unmarked_issues(rows(Issue).filter(workspace=workspace))
        if issues.exists():
            found.append(f"{issues.count()} work items no seed made")
        pages = self.unmarked_pages(rows(Page).filter(workspace=workspace), spec.pages)
        if pages.exists():
            found.append(f"{pages.count()} pages no seed made")
        return found

    def unmarked_issues(self, issues):
        return issues.exclude(external_source__in=SEED_SOURCES).exclude(created_by_id__in=self.bots)

    def unmarked_pages(self, pages, names=()):
        return (
            pages.exclude(external_source__in=SEED_SOURCES)
            .exclude(created_by_id__in=self.bots)
            .exclude(name__in=names)
            .exclude(name__startswith=SAMPLE)
        )

    def starter_untouched(self, project):
        """The starter project as the bot left it: nobody else added, changed or commented on anything in it."""
        made_by_bot = Q(created_by_id__in=self.bots)
        changed_by_bot = Q(updated_by_id__in=self.bots) | Q(updated_by__isnull=True)
        return not (
            rows(Issue).filter(project=project).exclude(made_by_bot & changed_by_bot).exists()
            or rows(IssueComment).filter(project=project).exclude(made_by_bot).exists()
            or rows(Page).filter(project_pages__project=project).exclude(made_by_bot & changed_by_bot).exists()
            or rows(Cycle).filter(project=project).exclude(made_by_bot).exists()
            or rows(Module).filter(project=project).exclude(made_by_bot).exists()
        )

    def remove_project(self, category, project, page_query):
        """A project and the pages that belong only to it."""
        pages = rows(Page).filter(page_query, project_pages__project=project)
        page_ids = list(pages.values_list("id", flat=True))
        self.note_files(Q(project=project) | Q(entity_identifier__in=[str(pk) for pk in page_ids]))
        label = f"{project.workspace.slug}/{project.identifier}"
        self.delete(category, rows(Project).filter(pk=project.pk), label)
        self.delete(category, rows(Page).filter(id__in=page_ids))

    # ---------------------------------------------------------------------------------------------- categories
    def clean_workspaces(self):
        for slug, spec in seed_workspaces().items():
            workspace = rows(Workspace).filter(slug=slug).first()
            if workspace is None:
                continue
            owner = rows(User).filter(pk=workspace.owner_id).first()
            foreign = self.foreign_in_workspace(workspace, spec)
            if owner is not None and not is_seed_email(owner.email):
                foreign.insert(0, f"its owner {owner.email} isn't a seed account")
            if foreign:
                self.result.kept.append((f"workspace {slug}", "; ".join(foreign)))
                self.clean_seed_projects(workspace, spec)
                continue
            self.note_files(Q(workspace=workspace))
            Profile.objects.filter(last_workspace_id=workspace.id).update(last_workspace_id=None)
            self.removed_workspaces.add(workspace.id)
            self.delete("workspaces", rows(Workspace).filter(pk=workspace.pk), slug)

    def clean_seed_projects(self, workspace, spec):
        """In a seed workspace that stays: the seed's own projects, while everything in them is still seed data."""
        for project in rows(Project).filter(workspace=workspace, identifier__in=spec.projects):
            issues = self.unmarked_issues(rows(Issue).filter(project=project))
            pages = self.unmarked_pages(rows(Page).filter(project_pages__project=project), spec.pages)
            comments = [
                comment
                for comment in rows(IssueComment).filter(project=project).select_related("created_by")
                if comment.created_by and not is_seed_email(comment.created_by.email)
            ]
            if issues.exists() or pages.exists() or comments:
                self.result.kept.append(
                    (
                        f"project {workspace.slug}/{project.identifier}",
                        "it has work items, pages or comments no seed made",
                    )
                )
                continue
            self.remove_project("workspaces", project, Q())

    def clean_starter(self):
        for project in rows(Project).filter(created_by_id__in=self.bots).select_related("workspace"):
            if project.workspace_id in self.removed_workspaces:
                continue
            if not self.starter_untouched(project):
                self.result.kept.append(
                    (f"starter project {project.workspace.slug}/{project.identifier}", "people have worked in it")
                )
                continue
            self.remove_project("starter", project, Q(created_by_id__in=self.bots))
        # the starter bots, once nothing they made is left
        for bot in rows(User).filter(id__in=self.bots):
            made = any(
                rows(model).filter(created_by_id=bot.id).exists() for model in (Project, Issue, Page, Cycle, Module)
            )
            if not made:
                self.delete_user("starter", bot)

    def clean_scenarios(self):
        marked = Q(external_source=SCENARIO_SOURCE)
        named = Q(name__startswith=SAMPLE)
        project_ids = set()
        for model, query in ((Issue, marked), (Cycle, marked), (Module, marked), (DraftIssue, marked),
                             (IssueView, named), (ProjectRelease, named)):  # fmt: skip
            project_ids |= set(rows(model).filter(query).values_list("project_id", flat=True))
        project_ids |= set(
            rows(ProjectPage).filter(page__external_source=SCENARIO_SOURCE).values_list("project_id", flat=True)
        )
        clearer = ScenarioCommand()
        for project in rows(Project).filter(id__in=project_ids).select_related("workspace"):
            before = self.scenario_rows()
            clearer.clear(project)
            self.result.removed["scenarios"] += before - self.scenario_rows()
            self.result.items["scenarios"].append(f"{project.workspace.slug}/{project.identifier}")

    def scenario_rows(self):
        """Rows in the tables scenario samples live in (its clear() reports work items only)."""
        models = (Issue, IssueActivity, IssueComment, Cycle, Module, Page, IssueView, ProjectRelease, DraftIssue)
        return sum(rows(model).count() for model in models)

    def clean_activity(self):
        samples = rows(WorkspaceActivityLog).filter(
            Q(user_agent__startswith=SAMPLE_AGENT_PREFIX) | Q(user_agent__startswith=demo.SEED_AGENT)
        )
        slugs = sorted(set(samples.values_list("workspace__slug", flat=True)))
        self.delete("activity", samples)
        self.result.items["activity"] += slugs

    def clean_deadlines(self):
        """seed_deadlines' sample cases (with their history) and due date changes, in any workspace."""
        from seed.management.commands.seed_deadlines import SAMPLE_CASE, SAMPLE_CHANGE

        case_ids = rows(DelayDecision).filter(decision="opened", comment__startswith=SAMPLE_CASE).values("case_id")
        cases = rows(DelayCase).filter(id__in=case_ids)
        slugs = sorted(set(cases.values_list("workspace__slug", flat=True)))
        self.delete("deadlines", cases)
        self.delete("deadlines", rows(WorkItemDeadline).filter(reason__startswith=SAMPLE_CHANGE))
        self.result.items["deadlines"] += slugs

    def clean_pictures(self):
        """The pictures a seed gave to people: the user-... files with a seed's picture names."""
        assets = rows(FileAsset).filter(
            entity_type__in=[FileAsset.EntityTypeContext.USER_AVATAR, FileAsset.EntityTypeContext.USER_COVER],
            asset__startswith="user-",
            attributes__name__in=sorted(SEED_PICTURE_NAMES),
        )
        ids = list(assets.values_list("id", flat=True))
        if not ids:
            return
        owners = sorted(
            set(
                rows(User)
                .filter(Q(avatar_asset_id__in=ids) | Q(cover_image_asset_id__in=ids))
                .values_list("email", flat=True)
            )
        )
        rows(User).filter(avatar_asset_id__in=ids).update(avatar_asset=None)
        rows(User).filter(cover_image_asset_id__in=ids).update(cover_image_asset=None)
        self.note_files(Q(id__in=ids))
        self.delete("pictures", rows(FileAsset).filter(id__in=ids))
        self.result.items["pictures"] += owners

    def clean_accounts(self):
        candidates = (
            rows(User)
            .filter(Q(email__in=EAGLELION_EMAILS) | Q(email__iendswith=f"@{demo.DEMO_DOMAIN}"), is_bot=False)
            .exclude(email__in=OWNER_EMAILS)
        )
        for user in candidates:
            if rows(InstanceAdmin).filter(user=user).exists() and not rows(InstanceAdmin).exclude(user=user).exists():
                self.result.kept.append((f"account {user.email}", "it's the only instance admin (add another first)"))
                continue
            if not self.delete_user("accounts", user):
                continue
            self.removed_accounts.add(user.email.lower())

    def delete_user(self, category, user):
        """
        Delete an account, unless that would take real work with it (a project it leads, a page it owns, a workspace
        it owns, ...). Such an account stays for that work, but can't sign in any more: no password, not active.
        """
        self.detach(user)
        lost = self.work_lost_with(user)
        if lost:
            what = ", ".join(f"{count} {name}" for name, count in sorted(lost.items()))
            rows(User).filter(pk=user.pk).update(is_active=False, password=make_password(None))
            self.result.kept.append(
                (
                    f"account {user.email}",
                    f"deleting it would delete work that stays ({what}); signing in is turned off",
                )
            )
            return False
        self.note_files(Q(user=user))
        self.delete(category, rows(User).filter(pk=user.pk), user.email if category == "accounts" else None)
        return True

    def detach(self, user):
        """Clear the optional links from work to the account (project lead, default assignee, ...)."""
        for model in WORK_MODELS:
            for link in model._meta.get_fields():
                if (
                    isinstance(link, models.ForeignKey)
                    and link.remote_field.model is User
                    and link.null
                    and link.remote_field.on_delete is models.CASCADE
                ):
                    rows(model).filter(**{link.name: user}).update(**{link.name: None})

    def work_lost_with(self, user):
        """The work deleting `user` would take with it, by kind (Django's own list of what a delete cascades to)."""
        collector = Collector(using=DEFAULT_DB_ALIAS)
        collector.collect([user])
        lost = Counter()
        for model, objects in collector.data.items():
            if model in WORK_MODELS and objects:
                lost[str(model._meta.verbose_name_plural)] += len(objects)
        for queryset in collector.fast_deletes:
            if queryset.model in WORK_MODELS:
                count = queryset.count()
                if count:
                    lost[str(queryset.model._meta.verbose_name_plural)] += count
        return lost
