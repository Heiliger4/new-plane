"""
Sample defects raised from one work item (Add to defect), so its Defects card has enough rows to show "See more".

    seed/run.sh work_item_defects --project CBESA                 the newest work item with defects, or the newest one
    seed/run.sh work_item_defects --project CBESA --item 117      CBESA-117
"""

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

# Module imports
from plane.db.models import Issue, Project, ProjectMember, QaBug, QaService, QaTestCase
from plane.qa.bugs import create_bug
from plane.qa.config import ensure_trackers

TARGET = 5
TITLES = [
    "Payment confirmation shows twice after a slow network",
    "Balance does not refresh after a transfer",
    "OTP field accepts letters",
    "Session expires while filling the transfer form",
    "Receipt PDF cuts off the reference number",
]


class Command(BaseCommand):
    help = "Add sample defects raised from one work item, up to five."

    def add_arguments(self, parser):
        parser.add_argument("--project", required=True, help="The project identifier, e.g. CBESA")
        parser.add_argument("--item", type=int, help="The work item number, e.g. 117 for CBESA-117")

    def handle(self, *args, **options):
        project = Project.objects.filter(identifier=options["project"].upper(), archived_at__isnull=True).first()
        if project is None:
            raise CommandError(f"No project with the identifier {options['project']}.")
        issues = Issue.issue_objects.filter(project=project)
        if options["item"]:
            issue = issues.filter(sequence_id=options["item"]).first()
        else:
            raised = QaBug.objects.filter(project=project, source_issue__isnull=False).order_by("-created_at").first()
            issue = raised.source_issue if raised else issues.order_by("-created_at").first()
        if issue is None:
            raise CommandError("No work item found.")

        have = QaBug.objects.filter(project=project, source_issue=issue).count()
        label = f"{project.identifier}-{issue.sequence_id}"
        if have >= TARGET:
            self.stdout.write(f"{label} already has {have} defects; nothing added.")
            return

        member = (
            ProjectMember.objects.filter(project=project, is_active=True, role__gte=15, member__is_bot=False)
            .select_related("member")
            .order_by("-role", "created_at")
            .first()
        )
        if member is None:
            raise CommandError(f"{project.name} has no members.")
        tracker = next(t for t in ensure_trackers(project.workspace_id) if t.has_test_cases)
        service = QaService.objects.filter(project=project, tracker=tracker).order_by("sort_order").first()
        cases = list(QaTestCase.objects.filter(service=service).order_by("number")[:6]) if service else []
        # the severity and priority keys the project's defects already use
        used = QaBug.objects.filter(project=project)
        severities = [s for s in used.values_list("severity", flat=True).distinct() if s] or [""]
        priorities = [p for p in used.values_list("priority", flat=True).distinct() if p] or [""]

        with transaction.atomic():
            for index in range(TARGET - have):
                create_bug(
                    project,
                    member.member,
                    {
                        "name": TITLES[index % len(TITLES)],
                        "severity": severities[index % len(severities)],
                        "priority": priorities[index % len(priorities)],
                    },
                    tracker=tracker,
                    module=service.module if service else None,
                    service=service,
                    test_result=None,
                    carry_evidence=False,
                    source_issue=issue,
                    cases=cases[index % max(len(cases), 1) :][:2] if cases else (),
                )
        self.stdout.write(f"{label} now has {TARGET} defects.")
