"""
Score one month's KPIs again for a demo workspace, so teamspaces made after that month was scored (e.g. Database Admin,
Scrum) get their winners for it, the same as Super Admin's "Recalculate KPI scores" for that month. Nothing else
changes: the earlier calculation stays (the newest one counts), work items and ratings are only read.

--dry-run scores the month inside a transaction that is rolled back and prints each teamspace's winner before and after,
so you can see what would change first.

    python manage.py seed_kpi_month --workspace eaglelion-tech --month 2026-09 --dry-run
    python manage.py seed_kpi_month --workspace eaglelion-tech --month 2026-09
"""

# Python imports
from datetime import date

# Django imports
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

# Module imports
from plane.db.models import KPICalculationStatus, User, Workspace
from plane.utils.kpi_framework.awards import employee_of_the_month
from plane.utils.kpi_framework.runner import CalculationInProgress, execute_run, start_run


class DryRun(Exception):
    """Raised to roll the preview back."""


def winners(workspace, month):
    _, _, results = employee_of_the_month(workspace.id, month, month=month)
    return {entry["global_team"].name: entry["winner"].member_id if entry["winner"] else None for entry in results}


class Command(BaseCommand):
    help = "Score one month's KPIs again for a demo workspace (new teamspaces get that month's winners)"

    def add_arguments(self, parser):
        parser.add_argument("--workspace", required=True, help="the workspace slug")
        parser.add_argument("--month", required=True, help="YYYY-MM, a month that has ended")
        parser.add_argument("--dry-run", action="store_true", help="show what would change, keep nothing")

    def handle(self, *args, **options):
        workspace = Workspace.objects.filter(slug=options["workspace"]).first()
        if workspace is None:
            raise CommandError(f"No workspace {options['workspace']}")
        try:
            year, month_number = (int(part) for part in options["month"].split("-"))
            month = date(year, month_number, 1)
        except ValueError:
            raise CommandError("--month takes YYYY-MM, e.g. 2026-09") from None

        before = winners(workspace, month)
        try:
            with transaction.atomic():
                try:
                    run, payload = start_run(workspace.id, "manual", month, user=workspace.owner)
                except CalculationInProgress:
                    raise CommandError(
                        "Another KPI calculation is running for this workspace; try again shortly"
                    ) from None
                run = execute_run(run, payload)
                if run.status != KPICalculationStatus.SUCCEEDED:
                    raise CommandError(f"The calculation failed: {run.error}")
                after = winners(workspace, month)
                if options["dry_run"]:
                    raise DryRun
        except DryRun:
            pass

        names = dict(
            User.objects.filter(id__in={*before.values(), *after.values()} - {None}).values_list("id", "first_name")
        )
        for team in sorted(set(before) | set(after)):
            old, new = names.get(before.get(team), "-"), names.get(after.get(team), "-")
            mark = "  (changes)" if before.get(team) != after.get(team) else ""
            self.stdout.write(f"{team:<20} {old:<14} -> {new}{mark}")
        self.stdout.write("Dry run: nothing kept." if options["dry_run"] else f"Scored {month:%B %Y} again.")
