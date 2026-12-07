"""
Sample QA test management data for one project, from a real ELST test case workbook (seed/data/qa/).

    seed/run.sh qa --project CBESA            turn QA testing on and import the workbook into the module BPS
    seed/run.sh qa --project CBESA --module CPS --file other.xlsx   another workbook as another module
    seed/run.sh qa --project CBESA --clear    remove the project's QA data again (services, cases, runs, results)

The workbook's results become the active run "Regression 6"; the services are shared between two QAs from the
project's members, and a planned "Smoke 12" run takes the smoke set. Running it again adds nothing twice.
"""

# Python imports
from pathlib import Path

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

# Module imports
from plane.db.models import (
    Module,
    Project,
    ProjectMember,
    QaEvidence,
    QaProjectSettings,
    QaSection,
    QaService,
    QaTestCase,
    QaTestResult,
    QaTestRun,
)
from plane.qa.config import ensure_trackers
from plane.qa.importer import apply_import, parse_workbook
from plane.qa.runs import create_run

DEFAULT_FILE = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "qa"
    / "Choice MFI BPS Testcases.xlsx"
)
RUN_NAME = "Regression 6"
SMOKE_RUN_NAME = "Smoke 12"


class Command(BaseCommand):
    help = "Import a test case workbook into a project's QA testing, as sample data."

    def add_arguments(self, parser):
        parser.add_argument(
            "--project", required=True, help="The project identifier, e.g. CBESA"
        )
        parser.add_argument(
            "--file", default=str(DEFAULT_FILE), help="The .xlsx workbook to import"
        )
        parser.add_argument(
            "--module",
            default="BPS",
            help="The project module the workbook goes into, made when missing (default BPS)",
        )
        parser.add_argument(
            "--clear", action="store_true", help="Remove the project's QA data instead"
        )

    def handle(self, *args, **options):
        projects = Project.objects.filter(
            identifier=options["project"].upper(), archived_at__isnull=True
        )
        if projects.count() != 1:
            raise CommandError(
                f"Expected one project with the identifier {options['project']}, found {projects.count()}."
            )
        project = projects.get()
        if options["clear"]:
            self.clear(project)
            return
        module_name = " ".join(options["module"].split())
        existing = Module.objects.filter(
            project=project, name__iexact=module_name
        ).first()
        if existing is not None and QaService.objects.filter(module=existing).exists():
            self.stdout.write(
                f"{project.name} / {module_name} already has test cases; nothing added."
            )
            return
        path = Path(options["file"])
        if not path.is_file():
            raise CommandError(f"No workbook at {path}")

        members = list(
            ProjectMember.objects.filter(
                project=project, is_active=True, role__gte=15, member__is_bot=False
            )
            .select_related("member")
            .order_by("-role", "created_at")
        )
        if not members:
            raise CommandError(f"{project.name} has no members to act as QA.")
        actor = members[0].member
        qas = [m.member for m in members[:2]]

        with path.open("rb") as handle:
            parsed = parse_workbook(handle)
        with transaction.atomic():
            project.qa_view = True
            project.save(update_fields=["qa_view", "updated_at"])
            settings = QaProjectSettings.objects.filter(
                project=project
            ).first() or QaProjectSettings.objects.create(project=project)
            # the workspace's tracker with test cases (QA), used by the project
            tracker = next(
                t for t in ensure_trackers(project.workspace_id) if t.has_test_cases
            )
            settings.trackers.add(tracker)
            # the project's own module (the Modules tab), made when the project has none of that name
            module = existing or Module.objects.create(
                project=project, name=module_name, description="", created_by=actor
            )
            qa_names = {item["name"]: str(qas[0].id) for item in parsed.qa_names()}
            stats = apply_import(
                project,
                actor,
                parsed,
                module=module,
                tracker=tracker,
                qa_users=qa_names,
                run_name=RUN_NAME,
            )

            # share the services between the two QAs, so the Overview's By QA has two rows
            run = QaTestRun.objects.get(pk=stats["run_id"])
            services = list(
                QaService.objects.filter(module=module, tracker=tracker).order_by(
                    "sort_order"
                )
            )
            if len(qas) > 1:
                second = [s.id for i, s in enumerate(services) if i % 2 == 1]
                QaTestResult.objects.filter(
                    run=run, case__service_id__in=second
                ).update(assigned_qa=qas[1])

            smoke = None
            if QaTestCase.objects.filter(
                service__module=module, is_smoke=True
            ).exists():
                smoke = create_run(
                    project,
                    actor,
                    module=module,
                    tracker=tracker,
                    name=SMOKE_RUN_NAME,
                    scope=QaTestRun.Scope.SMOKE,
                    service_qa={
                        str(s.id): [str(qas[i % len(qas)].id)]
                        for i, s in enumerate(services)
                    },
                    environment="UAT",
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"{project.name} / {module_name}: QA testing on; {stats['services_created']} services, {stats['cases_created']} test "
                f"cases, {stats['results']} results in {RUN_NAME}"
                + (f", and {SMOKE_RUN_NAME} planned" if smoke else "")
                + f". QA: {', '.join(q.display_name or q.email for q in qas)}."
            )
        )

    def clear(self, project):
        with transaction.atomic():
            QaEvidence.all_objects.filter(project=project).delete()
            QaTestResult.all_objects.filter(project=project).delete()
            QaTestRun.all_objects.filter(project=project).delete()
            QaTestCase.all_objects.filter(project=project).delete()
            QaSection.all_objects.filter(project=project).delete()
            QaService.all_objects.filter(project=project).delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"{project.name}: QA data removed (QA testing stays as it was)."
            )
        )
