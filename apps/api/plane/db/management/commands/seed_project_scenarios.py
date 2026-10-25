"""
Fill a project with a lot of sample work covering every scenario the app shows: work items in every state, priority,
type and estimate, with no / one / many assignees and labels, overdue, due today, due soon, undated and long-running
work, sub-items two levels deep, every kind of relation, comments, reactions, links, archived work, intake requests in
every status, sprints that are finished / running / upcoming / draft, modules in every status, releases, views and
pages (public, private, nested, locked, archived).

Everything added is marked (external_source = SOURCE, or a "[Sample]" name for records without that field), so
`--clear` removes exactly this and nothing real.

    python manage.py seed_project_scenarios --project NFLX
    python manage.py seed_project_scenarios --project NFLX --clear
"""

# Python imports
import random
import time
from datetime import datetime, timedelta

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

# Third party imports
from crum import impersonate

# Module imports
from plane.db.models import (
    Cycle,
    CycleIssue,
    DraftIssue,
    EstimatePoint,
    Intake,
    IntakeIssue,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    IssueLink,
    IssueReaction,
    IssueRelation,
    IssueSubscriber,
    IssueView,
    Label,
    Module,
    ModuleIssue,
    ModuleMember,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    ProjectRelease,
    ProjectReleaseIssue,
    State,
)
from plane.db.models.issue_type import ProjectIssueType

SOURCE = "eaglelion_scenarios"
SAMPLE = "[Sample]"

# (area, titles) the work items are drawn from; a banking super app
AREAS = {
    "Transfers": [
        "Instant transfer to other CBE accounts",
        "Interbank transfer through EthSwitch",
        "Scheduled and recurring transfers",
        "Transfer limits per customer tier",
        "Save frequent beneficiaries",
        "Transfer receipt as PDF and image",
        "Reverse a failed transfer automatically",
        "Show transfer fees before confirming",
    ],
    "Bill Payments": [
        "Pay electricity bills (EEU)",
        "Pay water bills by account number",
        "Airtime and data top-up for Ethio telecom",
        "School fee payments for partner schools",
        "Bill reminders before the due date",
        "Saved billers list",
    ],
    "Cards": [
        "Freeze and unfreeze a debit card",
        "Set card spending limits",
        "Request a replacement card",
        "Virtual card for online payments",
        "Card PIN change in the app",
    ],
    "Onboarding & KYC": [
        "Open an account with Fayda ID",
        "Selfie liveness check",
        "Upload proof of address",
        "Resume onboarding where the customer left off",
        "Branch appointment booking for KYC",
    ],
    "Loans & Credit": [
        "Salary advance eligibility check",
        "Loan repayment schedule view",
        "Early loan repayment",
        "Credit score explanation screen",
    ],
    "Merchant Payments": [
        "Pay a merchant by QR code",
        "Merchant settlement report",
        "Refund a merchant payment",
        "Tip the merchant after paying",
    ],
    "Security": [
        "Device binding on first sign-in",
        "Biometric sign-in on Android and iOS",
        "Session timeout after inactivity",
        "Alert on sign-in from a new device",
        "Rate limit OTP requests",
        "Mask account numbers in screenshots",
    ],
    "Platform": [
        "Move statement generation to a background job",
        "Cache exchange rates for 5 minutes",
        "Database index for transaction history",
        "Upgrade the API gateway",
        "Structured logs for the payments service",
        "Load test for month-end salary day",
        "Retry core banking calls with backoff",
    ],
}
BUGS = [
    "Balance shows the old value after a transfer",
    "Amharic text overlaps on the receipt",
    "App crashes when the camera permission is denied",
    "OTP arrives after it has expired",
    "Duplicate notification for one payment",
    "Statement PDF misses the last day of the month",
    "Wrong currency symbol on USD accounts",
    "Search returns closed accounts",
    "Dark mode makes the QR code unreadable",
    "Top-up succeeds but shows as failed",
]
SUB_ITEMS = ["Design the screen", "Build the API", "Write the tests", "Handle errors and empty states"]
COMMENTS = [
    "Looks good to me, ready for review.",
    "Blocked on the core banking sandbox, raised with the vendor.",
    "Shipped to staging, please test on a real device.",
    "Can we split this into two smaller items?",
    "Product confirmed the copy for this screen.",
    "Found an edge case with accounts in USD, adding a test.",
    "Moving this to the next sprint, the API isn't ready.",
    "Security review passed.",
]
LINKS = [
    ("Design in Figma", "https://www.figma.com/"),
    ("API contract", "https://swagger.io/specification/"),
    ("NBE directive", "https://nbe.gov.et/"),
]
REACTIONS = ["👍", "🎉", "👀", "🚀", "❤️"]

MODULES = [
    ("Card Management", "backlog", None, None),
    ("Loans & Credit", "planned", 21, 75),
    ("Bill Payments", "in-progress", -30, 25),
    ("Merchant Payments", "paused", -45, 15),
    ("Onboarding & KYC", "completed", -90, -10),
    ("Legacy USSD Bridge", "cancelled", -120, -60),
]
# (name, start offset, end offset) in days from today; None is a draft sprint with no dates
CYCLES = [
    ("Sprint 19", -84, -71),
    ("Sprint 20", -70, -57),
    ("Sprint 26", 17, 30),
    ("Hardening backlog", None, None),
]
RELEASES = [
    ("v3.2 Instant transfers", "released", "v3.2.0", -20),
    ("v3.3 Bills and cards", "unreleased", "v3.3.0", 14),
    ("v3.4 Merchant QR", "unreleased", "v3.4.0", 45),
    ("v3.1.1 Hotfix (dropped)", "cancelled", "v3.1.1", -40),
]
VIEWS = [
    ("Urgent work", "Urgent items across the app", "priority__in", "urgent"),
    ("In progress now", "Everything being worked on", "state_group__in", "started"),
    ("Security work", "Items labelled security", "label_id__in", "security"),
    ("Not started", "Backlog and to-do items", "state_group__in", "backlog,unstarted"),
]
PAGES = [
    (
        "Super app release checklist",
        0,
        "<h2>Before every release</h2><ul data-type='taskList'>"
        "<li data-type='taskItem' data-checked='true'><p>Regression suite green</p></li>"
        "<li data-type='taskItem' data-checked='true'><p>Security sign-off</p></li>"
        "<li data-type='taskItem' data-checked='false'><p>Store listing updated</p></li>"
        "<li data-type='taskItem' data-checked='false'><p>Support team briefed</p></li></ul>",
        {},
    ),
    (
        "Transfers architecture",
        0,
        "<h2>How a transfer flows</h2><ol><li><p>The app sends the request to the API gateway.</p></li>"
        "<li><p>The payments service checks limits and fraud rules.</p></li>"
        "<li><p>Core banking posts the debit and credit.</p></li>"
        "<li><p>The customer gets a push notification and a receipt.</p></li></ol>"
        "<table><tbody><tr><th><p>Step</p></th><th><p>Target time</p></th></tr>"
        "<tr><td><p>Limit check</p></td><td><p>50 ms</p></td></tr>"
        "<tr><td><p>Core banking</p></td><td><p>800 ms</p></td></tr></tbody></table>",
        {"child": True},
    ),
    (
        "Retro notes: Sprint 23",
        1,
        "<h2>What went well</h2><p>Instant transfers shipped on time.</p><h2>What to improve</h2>"
        "<p>Too many items carried over; size work smaller.</p>",
        {"locked": True},
    ),
    (
        "Old USSD integration notes",
        0,
        "<p>Kept for reference; the USSD bridge was retired.</p>",
        {"archived": True},
    ),
]


class Command(BaseCommand):
    help = "Fill a project with sample work covering every scenario (or remove it with --clear)"

    def add_arguments(self, parser):
        parser.add_argument("--project", required=True, help="Project identifier, e.g. NFLX")
        parser.add_argument("--workspace", default="eaglelion-system-technology", help="Workspace slug")
        parser.add_argument("--clear", action="store_true", help="Remove the sample data instead")

    def handle(self, *args, **options):
        project = Project.objects.filter(
            workspace__slug=options["workspace"], identifier=options["project"].upper()
        ).first()
        if project is None:
            raise CommandError(f"No project {options['project']!r} in workspace {options['workspace']!r}")

        with transaction.atomic():
            removed = self.clear(project)
            if options["clear"]:
                self.stdout.write(self.style.SUCCESS(f"Removed the sample data from {project.name} ({removed})."))
                return
            members = [
                pm.member
                for pm in ProjectMember.objects.filter(project=project, is_active=True, member__is_bot=False)
                .select_related("member")
                .order_by("created_at")
            ]
            if not members:
                raise CommandError("The project has no members.")
            self.random = random.Random(project.id.int % 100_000)
            self.today = timezone.localdate()
            self.project = project
            self.members = members
            with impersonate(members[0]):
                counts = self.seed()

        summary = ", ".join(f"{count} {name}" for name, count in counts.items())
        self.stdout.write(self.style.SUCCESS(f"Added to {project.name}: {summary}."))
        self.stdout.write(
            f"Remove it with: python manage.py seed_project_scenarios --project {project.identifier} --clear"
        )

    # ------------------------------------------------------------------ helpers
    def day(self, offset):
        return None if offset is None else self.today + timedelta(days=offset)

    def moment(self, offset, end=False):
        value = datetime.combine(self.day(offset), datetime.max.time() if end else datetime.min.time())
        return timezone.make_aware(value.replace(microsecond=0))

    def pick(self, items, low, high):
        return self.random.sample(items, min(len(items), self.random.randint(low, high)))

    def clear(self, project):
        """Hard-delete the sample records; assignees, labels, comments, relations and so on cascade with them."""
        issue_ids = list(Issue.all_objects.filter(project=project, external_source=SOURCE).values_list("id", flat=True))
        # activity rows point at work items without a cascade, so they go first
        IssueActivity.all_objects.filter(issue_id__in=issue_ids).delete()
        IssueActivity.all_objects.filter(issue_comment__issue_id__in=issue_ids).delete()
        Issue.all_objects.filter(id__in=issue_ids).delete()
        count = len(issue_ids)
        Cycle.all_objects.filter(project=project, external_source=SOURCE).delete()
        Module.all_objects.filter(project=project, external_source=SOURCE).delete()
        Page.all_objects.filter(project_pages__project=project, external_source=SOURCE).delete()
        IssueView.all_objects.filter(project=project, name__startswith=SAMPLE).delete()
        ProjectRelease.all_objects.filter(project=project, name__startswith=SAMPLE).delete()
        DraftIssue.all_objects.filter(project=project, external_source=SOURCE).delete()
        return f"{count} work items"

    # ------------------------------------------------------------------ seed
    def seed(self):
        project = self.project
        states = {state.group: [] for state in State.objects.filter(project=project)}
        for state in State.objects.filter(project=project).order_by("sequence"):
            states[state.group].append(state)
        triage = State.triage_objects.filter(project=project).first()
        labels = {label.name: label for label in Label.objects.filter(project=project)}
        types = [
            link.issue_type for link in ProjectIssueType.objects.filter(project=project).select_related("issue_type")
        ]
        points = list(EstimatePoint.objects.filter(estimate_id=project.estimate_id).order_by("key"))

        cycles = self.seed_cycles()
        current = Cycle.objects.filter(
            project=project, start_date__lte=timezone.now(), end_date__gte=timezone.now()
        ).first()
        modules = self.seed_modules()
        issues = self.seed_work_items(states, labels, types, points, cycles, current, modules)
        self.seed_relations(issues)
        self.seed_conversation(issues)
        intake = self.seed_intake(triage, states, issues, labels)
        releases = self.seed_releases(issues, labels)
        views = self.seed_views(labels)
        pages = self.seed_pages()
        drafts = self.seed_drafts()
        return {
            "work items": len(issues),
            "intake requests": intake,
            "sprints": len(cycles),
            "modules": len(modules),
            "releases": releases,
            "views": views,
            "pages": pages,
            "drafts": drafts,
        }

    def seed_cycles(self):
        cycles = []
        for index, (name, start, end) in enumerate(CYCLES):
            cycles.append(
                Cycle.objects.create(
                    project=self.project,
                    name=name,
                    description=f"{name} for {self.project.name}.",
                    start_date=None if start is None else self.moment(start),
                    end_date=None if end is None else self.moment(end, end=True),
                    owned_by=self.members[0],
                    sort_order=90000 + index,
                    external_source=SOURCE,
                )
            )
        return cycles

    def seed_modules(self):
        modules = {}
        for index, (name, status, start, target) in enumerate(MODULES):
            module = Module.objects.create(
                project=self.project,
                name=name,
                description=f"{name} work for {self.project.name}.",
                description_html=f"<p>{name} work for {self.project.name}.</p>",
                status=status,
                lead=self.random.choice(self.members),
                start_date=self.day(start),
                target_date=self.day(target),
                sort_order=90000 + index,
                external_source=SOURCE,
            )
            for member in self.pick(self.members, 2, 5):
                ModuleMember.objects.create(module=module, member=member, project=self.project)
            modules[name] = module
        return modules

    def due_scenario(self, group):
        """(start offset, due offset) covering overdue, today, this week, later, start only, none and long work."""
        roll = self.random.random()
        if group in ("completed", "cancelled"):
            return self.random.randint(-60, -20), self.random.randint(-19, -1)
        if roll < 0.18:
            return self.random.randint(-30, -10), self.random.randint(-9, -1)  # overdue
        if roll < 0.28:
            return self.random.randint(-7, -1), 0  # due today
        if roll < 0.45:
            return self.random.randint(-3, 0), self.random.randint(1, 6)  # due this week
        if roll < 0.62:
            return self.random.randint(0, 10), self.random.randint(11, 40)  # later
        if roll < 0.70:
            return self.random.randint(-5, 5), None  # start date only
        if roll < 0.78:
            return self.random.randint(-60, -40), self.random.randint(30, 60)  # long-running
        return None, None  # no dates

    def seed_work_items(self, states, labels, types, points, cycles, current, modules):
        project = self.project
        area_module = {
            "Bill Payments": "Bill Payments",
            "Cards": "Card Management",
            "Onboarding & KYC": "Onboarding & KYC",
            "Loans & Credit": "Loans & Credit",
            "Merchant Payments": "Merchant Payments",
        }
        groups = ["backlog", "unstarted", "started", "started", "completed", "completed", "cancelled"]
        priorities = ["urgent", "high", "high", "medium", "medium", "low", "none"]
        past = [cycle for cycle in cycles if cycle.end_date and cycle.end_date < timezone.now()]
        upcoming = [cycle for cycle in cycles if cycle.start_date and cycle.start_date > timezone.now()]
        draft = [cycle for cycle in cycles if cycle.start_date is None]
        type_by_name = {issue_type.name: issue_type for issue_type in types}
        story = type_by_name.get("Story") or (types[0] if types else None)
        bug = type_by_name.get("Bug") or story

        entries = [(area, title, story) for area, titles in AREAS.items() for title in titles]
        entries += [("Bugs", title, bug) for title in BUGS]
        # the same features again for business customers, so lists, boards and charts are well filled
        entries += [(area, f"{title} for business accounts", issue_type) for area, title, issue_type in entries]
        issues = []
        for index, (area, title, issue_type) in enumerate(entries):
            group = groups[index % len(groups)]
            state = self.random.choice(states.get(group) or states["unstarted"])
            start, due = self.due_scenario(group)
            if area == "Bugs":
                item_labels = ["bug"] + self.pick(["mobile", "frontend", "backend", "ux"], 0, 2)
            else:
                item_labels = self.pick([name for name in labels if name != "bug"], 0, 3)
            issue = Issue.objects.create(
                project=project,
                name=title,
                description_html=(
                    f"<p>{title} in the {project.name} app.</p><h3>Acceptance criteria</h3>"
                    "<ul><li><p>Works on Android, iOS and web</p></li><li><p>Amharic and English copy</p></li>"
                    "<li><p>Errors are shown in plain language</p></li></ul>"
                ),
                state=state,
                priority=priorities[(index * 3) % len(priorities)],
                type=issue_type,
                estimate_point=self.random.choice(points) if points and self.random.random() < 0.8 else None,
                start_date=self.day(start),
                target_date=self.day(due),
                external_source=SOURCE,
                external_id=f"item-{index}",
            )
            self.after_create(issue, item_labels, labels, assignees=self.pick(self.members, 0, 3))
            # sprints: finished work sits in past sprints, live work in the current one, some planned ahead
            if group in ("completed", "cancelled") and past:
                cycle = self.random.choice(past)
            elif group == "started" and current:
                cycle = current
            elif group == "unstarted":
                cycle = self.random.choice(upcoming + draft + [None]) if (upcoming or draft) else None
            else:
                cycle = None
            if cycle:
                CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)
            module = modules.get(area_module.get(area))
            if module:
                ModuleIssue.objects.create(module=module, issue=issue, project=project)
            if group == "completed" and due is not None:
                Issue.objects.filter(pk=issue.pk).update(completed_at=self.moment(due, end=True))
            issues.append(issue)

        # sub-items, two levels deep, under a handful of stories
        parents = [issue for issue in issues if issue.state.group in ("started", "unstarted")][:8]
        for parent_index, parent in enumerate(parents):
            for sub_index, sub_title in enumerate(SUB_ITEMS[: 2 + parent_index % 3]):
                group = ["completed", "started", "unstarted", "backlog"][sub_index % 4]
                child = Issue.objects.create(
                    project=project,
                    name=f"{sub_title}: {parent.name.lower()}",
                    description_html=f"<p>Part of {parent.name}.</p>",
                    state=self.random.choice(states.get(group) or states["unstarted"]),
                    priority=parent.priority,
                    type=type_by_name.get("Task") or parent.type,
                    parent=parent,
                    target_date=parent.target_date,
                    external_source=SOURCE,
                    external_id=f"sub-{parent_index}-{sub_index}",
                )
                self.after_create(child, [], labels, assignees=self.pick(self.members, 1, 1))
                issues.append(child)
                if sub_index == 0 and parent_index < 3:
                    grandchild = Issue.objects.create(
                        project=project,
                        name=f"Review copy for {sub_title.lower()}",
                        state=self.random.choice(states.get("unstarted") or states["backlog"]),
                        priority="low",
                        type=type_by_name.get("Task") or parent.type,
                        parent=child,
                        external_source=SOURCE,
                        external_id=f"sub-{parent_index}-{sub_index}-0",
                    )
                    self.after_create(grandchild, ["ux"], labels, assignees=[])
                    issues.append(grandchild)

        # archived: finished work that was tidied away
        archived = [issue for issue in issues if issue.state.group in ("completed", "cancelled")][:6]
        Issue.objects.filter(pk__in=[issue.pk for issue in archived]).update(archived_at=self.day(-2))
        return issues

    def after_create(self, issue, label_names, labels, assignees):
        project = self.project
        IssueActivity.objects.create(
            issue=issue,
            project=project,
            workspace_id=project.workspace_id,
            comment="created the work item",
            verb="created",
            actor=self.members[0],
            epoch=time.time(),
        )
        for member in assignees:
            IssueAssignee.objects.create(issue=issue, assignee=member, project=project)
            IssueSubscriber.objects.create(issue=issue, subscriber=member, project=project)
        for name in label_names:
            if name in labels:
                IssueLabel.objects.create(issue=issue, label=labels[name], project=project)

    def seed_relations(self, issues):
        pairs = [
            ("blocked_by", 0, 1),
            ("blocked_by", 2, 3),
            ("blocked_by", 4, 3),
            ("relates_to", 5, 6),
            ("relates_to", 7, 8),
            ("duplicate", 40, 41),
            ("start_before", 9, 10),
            ("finish_before", 11, 12),
            ("implemented_by", 13, 14),
        ]
        for relation_type, first, second in pairs:
            if second < len(issues):
                IssueRelation.objects.create(
                    issue=issues[first], related_issue=issues[second], relation_type=relation_type, project=self.project
                )

    def seed_conversation(self, issues):
        for index, issue in enumerate(issues):
            if index % 3 == 0:
                for author in self.pick(self.members, 1, 3):
                    text = self.random.choice(COMMENTS)
                    IssueComment.objects.create(
                        issue=issue,
                        project=self.project,
                        actor=author,
                        comment_html=f"<p>{text}</p>",
                        comment_stripped=text,
                    )
            if index % 4 == 0:
                for author in self.pick(self.members, 1, 3):
                    IssueReaction.objects.create(
                        issue=issue, project=self.project, actor=author, reaction=self.random.choice(REACTIONS)
                    )
            if index % 5 == 0:
                title, url = self.random.choice(LINKS)
                IssueLink.objects.create(issue=issue, project=self.project, title=title, url=url)

    def seed_intake(self, triage, states, issues, labels):
        intake = Intake.objects.filter(project=self.project).first()
        if intake is None or triage is None:
            return 0
        requests = [
            ("Customers can't find the transfer history filter", -2, "IN_APP"),
            ("Add Afaan Oromo to the app languages", -2, "EMAIL"),
            ("Show the branch opening hours", -2, "IN_APP"),
            ("Dark mode for the statement screen", 0, "IN_APP"),
            ("Pay traffic fines in the app", 0, "EMAIL"),
            ("Let me pay with crypto", -1, "IN_APP"),
            ("Change my phone number without a branch visit", 1, "IN_APP"),
            ("Balance not updated after a transfer", 2, "EMAIL"),
        ]
        duplicate_of = next((issue for issue in issues if issue.name.startswith("Balance shows")), None)
        for index, (title, status, source) in enumerate(requests):
            accepted = status == 1
            issue = Issue.objects.create(
                project=self.project,
                name=title,
                description_html=f"<p>{title}. Reported by a customer through the support team.</p>",
                state=(states.get("unstarted") or states["backlog"])[0] if accepted else triage,
                priority=["high", "medium", "low", "none"][index % 4],
                external_source=SOURCE,
                external_id=f"intake-{index}",
            )
            IntakeIssue.objects.create(
                intake=intake,
                issue=issue,
                project=self.project,
                status=status,
                source=source,
                source_email="customer.care@cbe.com.et" if source == "EMAIL" else None,
                snoozed_till=timezone.now() + timedelta(days=7) if status == 0 else None,
                duplicate_to=duplicate_of if status == 2 else None,
                external_source=SOURCE,
            )
        return len(requests)

    def seed_releases(self, issues, labels):
        done = [issue for issue in issues if issue.state.group == "completed"]
        live = [issue for issue in issues if issue.state.group in ("started", "unstarted")]
        for index, (name, status, tag, target) in enumerate(RELEASES):
            release = ProjectRelease.objects.create(
                project=self.project,
                name=f"{SAMPLE} {name}",
                status=status,
                tag=tag,
                lead=self.random.choice(self.members),
                target_date=self.day(target),
                actual_date=self.day(target) if status == "released" else None,
                description_html=f"<p>{name}.</p>",
                sort_order=90000 + index,
            )
            for issue in (done if status == "released" else live)[index * 4 : index * 4 + 4]:
                ProjectReleaseIssue.objects.create(release=release, issue=issue, project=self.project)
        return len(RELEASES)

    def seed_views(self, labels):
        for index, (name, description, key, value) in enumerate(VIEWS):
            if key == "label_id__in":
                if value not in labels:
                    continue
                value = str(labels[value].id)
            IssueView.objects.create(
                project=self.project,
                workspace=self.project.workspace,
                name=f"{SAMPLE} {name}",
                description=description,
                query={},
                rich_filters={key: value},
                owned_by=self.members[0],
                access=1,
                sort_order=90000 + index,
            )
        return len(VIEWS)

    def seed_pages(self):
        parent = None
        for name, access, html, flags in PAGES:
            page = Page.objects.create(
                workspace=self.project.workspace,
                name=name,
                description_html=html,
                owned_by=self.members[0],
                access=access,
                parent=parent if flags.get("child") else None,
                is_locked=bool(flags.get("locked")),
                archived_at=self.day(-3) if flags.get("archived") else None,
                external_source=SOURCE,
            )
            ProjectPage.objects.create(workspace=self.project.workspace, project=self.project, page=page)
            parent = parent or page
        return len(PAGES)

    def seed_drafts(self):
        titles = ["Draft: export statements to Excel", "Draft: savings goals", "Draft: split a bill with friends"]
        for title in titles:
            DraftIssue.objects.create(
                workspace=self.project.workspace,
                project=self.project,
                name=title,
                priority="medium",
                external_source=SOURCE,
            )
        return len(titles)
