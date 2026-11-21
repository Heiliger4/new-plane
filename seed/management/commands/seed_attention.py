"""
Fill a workspace with projects that put every kind of item on the dashboard's "Needs your attention" list, to try
where each one leads: a single overdue work item and a single blocked one (open the item itself), several of each
(open the project with that card picked), a sprint behind schedule and one ending within days (open the sprint),
two people with a heavy load (open People with them unfolded) and projects that haven't started. There are more
than seven, so the list shows its "Show all" button too.

Dates are counted from today, so running it again (it replaces what it made before) keeps the list current. Every
active member of the workspace (guests aside) joins the projects, so whoever signs in sees them. The projects carry
external_source = SOURCE: `--clear` removes them, and so does seed/cleanup.sh (scenarios).

    python manage.py seed_attention --workspace elst
    python manage.py seed_attention --workspace elst --clear
"""

# Python imports
from datetime import datetime, time, timedelta

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

# Third party imports
from crum import impersonate

# Module imports
from plane.db.models import (
    DEFAULT_STATES,
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueRelation,
    Project,
    ProjectMember,
    State,
    Workspace,
    WorkspaceMember,
)

SOURCE = "eaglelion_attention"
GUEST = 5
MIN_MEMBERS = 6

# (identifier, name, description)
PROJECTS = (
    ("ATTPAY", "Payments Gateway", "One overdue work item: the attention item opens it directly."),
    ("ATTMOB", "Mobile Banking v2", "Six overdue items, one blocked, and a sprint behind schedule."),
    ("ATTLOAN", "Loan Origination", "Three blocked items and a sprint that ends in two days."),
    ("ATTKIOSK", "Branch Kiosk", "Planned but not started: everything is still in the backlog."),
    ("ATTDWH", "Data Warehouse", "Not started: no work items yet."),
)


def project_rows(workspace):
    """What this seed made in `workspace`, soft-deleted projects included."""
    return Project._base_manager.filter(workspace=workspace, external_source=SOURCE)


class Command(BaseCommand):
    help = 'Projects that fill the dashboard\'s "Needs your attention" list with every kind of item.'

    def add_arguments(self, parser):
        parser.add_argument("--workspace", required=True, help="Workspace slug")
        parser.add_argument("--clear", action="store_true", help="Remove what this seed added")

    def handle(self, *args, **options):
        workspace = Workspace.objects.filter(slug=options["workspace"]).first()
        if workspace is None:
            raise CommandError(f"No workspace {options['workspace']}")
        removed = self.clear(workspace)
        if options["clear"]:
            self.stdout.write(f"Removed {removed} attention sample project(s) from {workspace.slug}")
            return
        people = list(
            WorkspaceMember.objects.filter(workspace=workspace, is_active=True, role__gt=GUEST)
            .select_related("member")
            .order_by("member__display_name")
        )
        # a heavy load is measured against the team's average, so there has to be a team to compare with
        if len(people) < MIN_MEMBERS:
            raise CommandError(f"{workspace.slug} needs at least {MIN_MEMBERS} members to share the work out")
        owner = next((m.member for m in people if m.member_id == workspace.owner_id), people[0].member)
        with transaction.atomic(), impersonate(owner):
            self.seed(workspace, owner, people)
        self.stdout.write(
            f"Added {len(PROJECTS)} attention sample projects to {workspace.slug} "
            f"(remove them with --clear); every member can see them"
        )

    def clear(self, workspace):
        projects = project_rows(workspace)
        count = projects.count()
        projects.delete()
        return count

    # ------------------------------------------------------------------------------------------------ seeding
    def seed(self, workspace, owner, people):
        self.today = timezone.localdate()
        self.workspace = workspace
        self.owner = owner
        # the first two members carry most of the work, so they show up as heavily loaded
        self.heavy = [people[0].member, people[1].member]
        self.others = [membership.member for membership in people[2:]]
        self.turn = 0

        projects = {}
        for identifier, name, description in PROJECTS:
            project = Project.objects.create(
                workspace=workspace,
                identifier=identifier,
                name=name,
                description=description,
                network=2,
                cycle_view=True,
                module_view=True,
                external_source=SOURCE,
            )
            for membership in people:
                ProjectMember.objects.create(
                    project=project, member=membership.member, role=20 if membership.role >= 20 else 15
                )
            states = {}
            for state in DEFAULT_STATES:
                states.setdefault(
                    state["group"],
                    State.objects.create(
                        project=project,
                        name=state["name"],
                        color=state["color"],
                        sequence=state["sequence"],
                        group=state["group"],
                        default=state.get("default", False),
                    ),
                )
            projects[identifier] = (project, states)

        self.payments(*projects["ATTPAY"])
        self.mobile(*projects["ATTMOB"])
        self.loans(*projects["ATTLOAN"])
        self.kiosk(*projects["ATTKIOSK"])
        # ATTDWH stays empty: a project with no work items yet

    def day(self, offset):
        return self.today + timedelta(days=offset)

    def assignee(self, heavy=False):
        """Most work goes to the two heavily loaded people; the rest is shared round the others."""
        if heavy or not self.others:
            person = self.heavy[self.turn % 2]
        else:
            person = self.others[self.turn % len(self.others)]
        self.turn += 1
        return person

    def item(self, project, states, name, group, due=None, heavy=True, done_days_ago=None, assigned=True):
        issue = Issue.objects.create(
            project=project,
            name=name,
            state=states[group],
            priority="high" if due is not None and due < 0 else "medium",
            target_date=self.day(due) if due is not None else None,
            start_date=self.day(min(due, 0) - 7) if due is not None else None,
            external_source=SOURCE,
        )
        if assigned:
            IssueAssignee.objects.create(issue=issue, assignee=self.assignee(heavy), project=project)
        if group == "completed":
            finished = timezone.make_aware(datetime.combine(self.day(-(done_days_ago or 1)), time(10)))
            Issue.objects.filter(pk=issue.pk).update(completed_at=finished)
        return issue

    def sprint(self, project, name, started_days_ago, ends_in_days, issues):
        midnight = time(0)
        cycle = Cycle.objects.create(
            project=project,
            name=name,
            start_date=timezone.make_aware(datetime.combine(self.day(-started_days_ago), midnight)),
            end_date=timezone.make_aware(datetime.combine(self.day(ends_in_days), time(23, 59))),
            owned_by=self.owner,
            external_source=SOURCE,
        )
        for issue in issues:
            CycleIssue.objects.create(cycle=cycle, issue=issue, project=project)
        return cycle

    def blocked(self, project, issue, blocker):
        IssueRelation.objects.create(issue=issue, related_issue=blocker, relation_type="blocked_by", project=project)

    def payments(self, project, states):
        self.item(project, states, "Reconcile card settlements with the bank", "started", due=-5)
        self.item(project, states, "Retry failed payouts", "completed", due=-2, done_days_ago=3)
        self.item(project, states, "Gateway health dashboard", "completed", due=-1, done_days_ago=1)
        self.item(project, states, "Support refunds through the gateway", "started", due=9, heavy=False)

    def mobile(self, project, states):
        overdue = [
            self.item(project, states, name, group, due=due)
            for name, group, due in (
                ("Biometric sign-in on Android", "started", -21),
                ("Card freeze and unfreeze", "started", -12),
                ("Push notifications for transfers", "unstarted", -9),
                ("Dark mode for every screen", "unstarted", -6),
                ("Accessibility review of the transfer flow", "started", -4),
                ("Crash on low-memory phones", "started", -1),
            )
        ]
        blocker = self.item(project, states, "Bank partner sandbox access", "unstarted", due=6, heavy=False)
        waiting = self.item(project, states, "Wallet top-up from partner banks", "unstarted", due=8)
        self.blocked(project, waiting, blocker)
        done = [
            self.item(project, states, f"Onboarding screen {n}", "completed", due=-8 + n, done_days_ago=8 - n)
            for n in (1, 2)
        ]
        # the rest of the release, not in the sprint: enough open work for the two people to stand out as overloaded
        for n, name in enumerate(
            (
                "Statement download as PDF",
                "Beneficiary search",
                "Spending insights screen",
                "In-app support chat",
                "Bill reminders",
                "QR payments at merchants",
                "Savings goals",
                "Multi-language support",
            )
        ):
            self.item(project, states, name, "unstarted", due=14 + n)
        # 10 days in, 4 to go (about 70% of its time used) with 2 of 10 items done: behind schedule
        self.sprint(
            project, "Sprint 7", started_days_ago=10, ends_in_days=4, issues=overdue + [blocker, waiting] + done
        )

    def loans(self, project, states):
        blockers = [
            self.item(project, states, name, "unstarted", due=due, heavy=False)
            for name, due in (
                ("Credit bureau API contract", 5),
                ("Collateral valuation rules", 7),
                ("Core banking loan account API", 10),
            )
        ]
        for name, blocker in zip(
            ("Automatic credit score check", "Collateral photo upload", "Loan disbursement to the account"), blockers
        ):
            self.blocked(project, self.item(project, states, name, "started", due=12), blocker)
        done = [
            self.item(project, states, f"Loan application step {n}", "completed", due=-10 + n, done_days_ago=10 - n)
            for n in range(1, 9)
        ]
        remaining = [
            self.item(project, states, name, "started", due=2)
            for name in ("Loan officer review queue", "Applicant notifications")
        ]
        # 12 days in, ending in 2: 8 of 10 done keeps it on pace, but 2 items are still open as it ends
        self.sprint(project, "Sprint 3", started_days_ago=12, ends_in_days=2, issues=done + remaining)

    def kiosk(self, project, states):
        for name in ("Kiosk hardware shortlist", "Queue ticket printing", "Cash deposit flow", "Branch rollout plan"):
            # nobody has picked up a project that hasn't started (and so the two heavy loads stand out anywhere)
            self.item(project, states, name, "backlog", assigned=False)
