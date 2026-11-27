"""
Remove everything the seeds added, so the database holds only real data before it goes to production.
What counts as seed data, and what is kept, is in seed/lib/cleanup.py.

    python manage.py seed_cleanup                        # what would be removed (changes nothing)
    python manage.py seed_cleanup --delete               # remove it, after typing "delete" to confirm
    python manage.py seed_cleanup --delete --no-input    # remove it without asking (scripts)
    python manage.py seed_cleanup --only starter,activity
"""

# Python imports
import sys

# Django imports
from django.core.management.base import BaseCommand, CommandError

# Module imports
from seed.lib.cleanup import CATEGORIES, NOT_REMOVED, Cleanup

TITLES = {
    "workspaces": "Seed workspaces",
    "starter": "Starter projects",
    "scenarios": "Scenario samples",
    "activity": "Sample activity log entries",
    "deadlines": "Sample missed-deadline cases",
    "pictures": "Seed profile pictures",
    "accounts": "Seed accounts",
}


class Command(BaseCommand):
    help = "Remove the demo and sample data the seeds added (a dry run unless --delete is given)"

    def add_arguments(self, parser):
        parser.add_argument("--delete", action="store_true", help="Really remove it (otherwise only list it)")
        parser.add_argument("--no-input", action="store_true", help="With --delete: don't ask to confirm")
        parser.add_argument("--only", help=f"Comma-separated categories: {', '.join(CATEGORIES)}")

    def handle(self, *args, **options):
        only = [name.strip() for name in (options["only"] or "").split(",") if name.strip()] or list(CATEGORIES)
        unknown = sorted(set(only) - set(CATEGORIES))
        if unknown:
            raise CommandError(f"Unknown categories: {', '.join(unknown)} (choose from {', '.join(CATEGORIES)})")

        plan = Cleanup(only).run(dry_run=True)
        self.report(plan, done=False)
        if not options["delete"]:
            self.stdout.write("Nothing was changed. Remove it with --delete.")
            return
        if not sum(plan.removed.values()):
            self.stdout.write(self.style.SUCCESS("There is no seed data to remove."))
            return
        if not options["no_input"]:
            if not sys.stdin.isatty():
                raise CommandError("Not asking without a terminal: add --no-input to remove it anyway.")
            answer = input('This deletes the rows above for good. Type "delete" to go ahead: ')
            if answer.strip() != "delete":
                raise CommandError("Stopped; nothing was changed.")

        result = Cleanup(only).run(dry_run=False)
        self.report(result, done=True)
        for error in result.storage_errors:
            self.stderr.write(self.style.WARNING(f"Object storage: {error} (the database cleanup still went through)"))
        self.stdout.write(self.style.SUCCESS("Seed data removed."))

    def report(self, result, done):
        verb = "Removed" if done else "Would remove"
        self.stdout.write(f"{verb}:")
        for category in CATEGORIES:
            items = result.items[category]
            count = result.removed[category]
            listed = f": {', '.join(items[:12])}{' ...' if len(items) > 12 else ''}" if items else ""
            self.stdout.write(f"  {TITLES[category]:<30} {count:>6} rows{listed}")
        if result.files:
            self.stdout.write(f"  {'Stored files':<30} {len(result.files):>6} files")
        if result.kept and not done:
            self.stdout.write("Kept (not only seed data):")
            for what, why in result.kept:
                self.stdout.write(f"  {what}: {why}")
        if done and result.credentials:
            self.stdout.write(f"  seed/credentials.md: {result.credentials}")
        elif not done and result.items["accounts"]:
            self.stdout.write("  seed/credentials.md: goes with the accounts (rows for accounts that stay are kept)")
        if not done:
            self.stdout.write("Not removed by this command:")
            for note in NOT_REMOVED:
                self.stdout.write(f"  - {note}")
