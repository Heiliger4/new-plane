"""
Clear the calculated KPI scores, so the leaderboards show no score ("–") until the scores are calculated again.

What goes (results calculated from the work, which can be worked out again):
- the KPI framework's calculation runs and every member's score in them (the KPI leaderboard and member pages);
- the performance module's KPI evaluations and the underperformance flags raised from them (the monthly
  leaderboard and Employee of the Month);
- the points developers earned (the monthly leaderboard's points), unless --keep-points.

What stays: the KPIs and templates themselves, the ratings people gave each other, rewards, award images and every
work item. The daily KPI calculation (Celery beat) works the KPI framework's scores out again from the work on its
next run; "Recalculate KPI scores" on the KPI leaderboard brings them back sooner.

Without --yes nothing changes: the command counts what would be cleared.

    python manage.py reset_kpi_scores                           # count, per workspace
    python manage.py reset_kpi_scores --workspace eaglelion-tech # only this workspace (repeatable)
    python manage.py reset_kpi_scores --yes                     # clear them
    python manage.py reset_kpi_scores --yes --keep-points       # clear the scores, keep the points
"""

# Django imports
from django.core.management import BaseCommand, CommandError
from django.db import transaction

# Module imports
from plane.db.models import (
    DeveloperPointLedger,
    KPICalculationRun,
    KPIEvaluation,
    KPIScoreSnapshot,
    UnderperformanceFlag,
    Workspace,
)


def scored_models(keep_points):
    """(label, model) of the calculated results, the rows that depend on others first."""
    models = [
        ("KPI framework scores (per member, per run)", KPIScoreSnapshot),
        ("KPI framework calculation runs", KPICalculationRun),
        ("Underperformance flags", UnderperformanceFlag),
        ("KPI evaluations (monthly leaderboard)", KPIEvaluation),
    ]
    if not keep_points:
        models.append(("Points earned (monthly leaderboard)", DeveloperPointLedger))
    return models


class Command(BaseCommand):
    help = "Clear the calculated KPI scores (both leaderboards); without --yes it only counts them."

    def add_arguments(self, parser):
        parser.add_argument(
            "--workspace", action="append", dest="workspaces", help="Only this workspace's slug (repeatable)."
        )
        parser.add_argument("--keep-points", action="store_true", help="Keep the points developers earned.")
        parser.add_argument("--yes", action="store_true", help="Clear them (otherwise only count).")

    def handle(self, *args, **options):
        workspaces = Workspace.objects.order_by("slug")
        if options["workspaces"]:
            workspaces = workspaces.filter(slug__in=options["workspaces"])
            missing = set(options["workspaces"]) - set(workspaces.values_list("slug", flat=True))
            if missing:
                raise CommandError(f"No workspace with the slug: {', '.join(sorted(missing))}")

        models = scored_models(options["keep_points"])
        total = 0
        for workspace in workspaces:
            counts = [(label, model.all_objects.filter(workspace_id=workspace.id).count()) for label, model in models]
            if not any(count for _, count in counts):
                continue
            self.stdout.write(self.style.MIGRATE_HEADING(workspace.slug))
            for label, count in counts:
                self.stdout.write(f"  {count:>7}  {label}")
                total += count

            if options["yes"]:
                with transaction.atomic():
                    # for good (all_objects: soft-deleted rows too), so nothing calculated before comes back
                    for _, model in models:
                        model.all_objects.filter(workspace_id=workspace.id).delete()

        if total == 0:
            self.stdout.write("Nothing to clear.")
        elif options["yes"]:
            self.stdout.write(self.style.SUCCESS(f"Cleared {total} rows. The leaderboards show no scores now."))
        else:
            self.stdout.write(self.style.WARNING(f"{total} rows would be cleared. Run again with --yes to clear them."))
