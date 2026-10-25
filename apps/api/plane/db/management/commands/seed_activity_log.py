"""
Fill a workspace's activity log with sample entries so the page can be seen with data, built from the workspace's
real people, projects, work items, states, labels, cycles and modules. Every sample entry is marked (its user agent
is SAMPLE_AGENT), so `--clear` removes exactly these and nothing real.

    python manage.py seed_activity_log --workspace eaglelion-system-technology
    python manage.py seed_activity_log --workspace eaglelion-system-technology --clear
"""

# Python imports
import random
from datetime import timedelta

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

# Module imports
from plane.db.models import (
    Cycle,
    Issue,
    Label,
    Module,
    Project,
    State,
    Workspace,
    WorkspaceActivityLog,
    WorkspaceMember,
)

SAMPLE_AGENT = "Eaglelion sample data (Mozilla/5.0 X11; Linux x86_64 Chrome/130)"
DEVICES = [
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36 Edg/130",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) Version/17.5 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 14) Chrome/130 Mobile Safari/537.36",
]


class Command(BaseCommand):
    help = "Add sample activity log entries to a workspace (or remove them with --clear)"

    def add_arguments(self, parser):
        parser.add_argument("--workspace", required=True, help="Workspace slug")
        parser.add_argument("--days", type=int, default=21, help="How many days back to fill (max 30)")
        parser.add_argument("--clear", action="store_true", help="Remove the sample entries instead")

    def handle(self, *args, **options):
        workspace = Workspace.objects.filter(slug=options["workspace"]).first()
        if workspace is None:
            raise CommandError(f"No workspace with slug {options['workspace']!r}")
        samples = WorkspaceActivityLog.objects.filter(
            workspace=workspace, user_agent__startswith="Eaglelion sample data"
        )
        if options["clear"]:
            count, _ = samples.delete()
            self.stdout.write(self.style.SUCCESS(f"Removed {count} sample entries."))
            return
        samples.delete()

        random.seed(workspace.id.int % 10_000)
        people = list(
            WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member__is_bot=False).select_related(
                "member"
            )
        )
        projects = list(Project.objects.filter(workspace=workspace))
        if not people or not projects:
            raise CommandError("The workspace needs members and at least one project.")
        issues = list(Issue.issue_objects.filter(workspace=workspace).select_related("project")[:300])
        states = list(State.objects.filter(workspace=workspace))
        labels = list(Label.objects.filter(workspace=workspace))
        cycles = list(Cycle.objects.filter(workspace=workspace))
        modules = list(Module.objects.filter(workspace=workspace))

        def issue_label(issue):
            return f"{issue.project.identifier}-{issue.sequence_id} {issue.name}"

        entries = []
        now = timezone.now()
        days = max(1, min(30, options["days"]))

        def add(when, person, action, resource_type, resource_name, project=None, changes=None, verb="", **extra):
            entries.append(
                WorkspaceActivityLog(
                    workspace=workspace,
                    actor=person.member,
                    action=action,
                    resource_type=resource_type,
                    resource_name=resource_name[:500],
                    verb=verb,
                    project_id=project.id if project else None,
                    project_name=project.name if project else "",
                    changes=changes or [],
                    method={"create": "POST", "update": "PATCH", "delete": "DELETE"}.get(action, "POST"),
                    path=f"/sample/{resource_type}/",
                    status_code=200,
                    ip_address=f"196.188.{random.randint(1, 250)}.{random.randint(1, 250)}",
                    user_agent=SAMPLE_AGENT if verb.startswith("sign") else f"{SAMPLE_AGENT} {random.choice(DEVICES)}",
                    created_at=when,
                    **extra,
                )
            )

        for day in range(days):
            date = now - timedelta(days=day)
            # quieter weekends
            busy = 4 if date.weekday() >= 5 else random.randint(10, 26)
            for _ in range(busy):
                hour = random.choice([8, 9, 9, 10, 10, 11, 11, 12, 14, 14, 15, 15, 16, 16, 17, 18])
                when = date.replace(hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59))
                if when > now:
                    when = now - timedelta(minutes=random.randint(1, 50))
                person = random.choice(people)
                kind = random.random()
                if issues and kind < 0.55:
                    issue = random.choice(issues)
                    roll = random.random()
                    if roll < 0.45 and states:
                        state = random.choice([s for s in states if s.project_id == issue.project_id] or states)
                        changes = [{"field": "state_id", "value": str(state.id)}]
                        if random.random() < 0.4:
                            changes.append({"field": "priority", "value": random.choice(["urgent", "high", "medium"])})
                        add(when, person, "update", "issue", issue_label(issue), issue.project, changes)
                    elif roll < 0.6:
                        assignee = random.choice(people)
                        add(
                            when,
                            person,
                            "update",
                            "issue",
                            issue_label(issue),
                            issue.project,
                            [{"field": "assignee_ids", "value": [str(assignee.member_id)]}],
                        )
                    elif roll < 0.72 and labels:
                        add(
                            when,
                            person,
                            "update",
                            "issue",
                            issue_label(issue),
                            issue.project,
                            [{"field": "label_ids", "value": [str(random.choice(labels).id)]}],
                        )
                    elif roll < 0.82:
                        add(
                            when,
                            person,
                            "update",
                            "issue",
                            issue_label(issue),
                            issue.project,
                            [
                                {
                                    "field": "target_date",
                                    "value": (date + timedelta(days=random.randint(2, 14))).date().isoformat(),
                                }
                            ],
                        )
                    else:
                        add(
                            when,
                            person,
                            "create",
                            "comment",
                            random.choice(
                                [
                                    "Looks good to me.",
                                    "Blocked on the API review.",
                                    "Shipped to staging.",
                                    "Can we split this into two tasks?",
                                    "Fixed in the latest build.",
                                ]
                            ),
                            issue.project,
                            [{"field": "comment_html", "value": None, "opaque": True}],
                            parent_type="issue",
                            parent_id=str(issue.id),
                            parent_name=issue_label(issue),
                        )
                elif kind < 0.68:
                    project = random.choice(projects)
                    add(
                        when,
                        person,
                        "create",
                        "issue",
                        random.choice(
                            [
                                "Add fingerprint sign-in",
                                "Fix the transfer receipt",
                                "Improve search speed",
                                "Update onboarding copy",
                                "Handle expired sessions",
                                "Export statements to PDF",
                            ]
                        ),
                        project,
                        [{"field": "priority", "value": random.choice(["high", "medium", "low"])}],
                    )
                elif kind < 0.74 and cycles:
                    cycle = random.choice(cycles)
                    project = next((p for p in projects if p.id == cycle.project_id), None)
                    add(
                        when,
                        person,
                        "create",
                        "cycle work item",
                        cycle.name,
                        project,
                        [{"field": "issues", "value": [str(random.choice(issues).id)] if issues else []}],
                        parent_type="cycle",
                        parent_id=str(cycle.id),
                        parent_name=cycle.name,
                    )
                elif kind < 0.78 and modules:
                    module = random.choice(modules)
                    project = next((p for p in projects if p.id == module.project_id), None)
                    add(
                        when,
                        person,
                        "update",
                        "module",
                        module.name,
                        project,
                        [{"field": "status", "value": "in-progress"}],
                    )
                elif kind < 0.82 and issues:
                    issue = random.choice(issues)
                    add(when, person, "delete", "issue", issue_label(issue), issue.project)
                elif kind < 0.86:
                    project = random.choice(projects)
                    add(
                        when,
                        person,
                        "update",
                        "project",
                        project.name,
                        project,
                        [{"field": "description_html", "value": None, "opaque": True}],
                    )
                else:
                    add(
                        when,
                        person,
                        "action",
                        "account",
                        person.member.display_name,
                        verb=random.choice(
                            ["sign-in", "sign-in", "sign-in", "two-factor-confirmed", "sign-out", "sign-in-failed"]
                        ),
                        changes=[{"field": "method", "value": "password"}],
                    )

            # two people acting at exactly the same moment, every few days
            if len(people) > 1 and issues and day % 3 == 0:
                when = date.replace(hour=11, minute=30, second=0)
                if when <= now:
                    first, second = random.sample(people, 2)
                    issue = random.choice(issues)
                    add(
                        when,
                        first,
                        "update",
                        "issue",
                        issue_label(issue),
                        issue.project,
                        [{"field": "priority", "value": "urgent"}],
                    )
                    add(
                        when,
                        second,
                        "create",
                        "comment",
                        "On it.",
                        issue.project,
                        [{"field": "comment_html", "value": None, "opaque": True}],
                        parent_type="issue",
                        parent_id=str(issue.id),
                        parent_name=issue_label(issue),
                    )

        WorkspaceActivityLog.objects.bulk_create(entries, batch_size=500)
        self.stdout.write(
            self.style.SUCCESS(
                f"Added {len(entries)} sample entries over {days} days to {workspace.name}. "
                f"Remove them with: python manage.py seed_activity_log --workspace {workspace.slug} --clear"
            )
        )
