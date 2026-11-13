"""
Erase, for good, the accounts of people who were deleted from the portal (Settings, Members, "Delete permanently",
before that action was removed), so their email addresses are free and gone from the database.

Only accounts that were deleted that way and are now in no workspace at all are touched: turned off, every workspace
membership deleted, and not an instance admin. Without --yes nothing changes: the command lists who would be erased
and what goes with them. Work items, pages and comments they created stay (their author becomes empty); their
assignments, mentions, subscriptions, sessions and other personal rows are removed with the account.

    python manage.py purge_deleted_members                      # list who would be erased
    python manage.py purge_deleted_members --email a@b.com      # only these addresses (repeatable)
    python manage.py purge_deleted_members --yes                # erase them
"""

# Python imports
from collections import Counter

# Django imports
from django.core.management import BaseCommand
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models.deletion import Collector

# Module imports
from plane.db.models import User, WorkspaceMember
from plane.license.models import InstanceAdmin


def deleted_accounts(emails=None):
    """Accounts deleted from the portal that are in no workspace any more."""
    deleted_from_portal = WorkspaceMember.all_objects.filter(deleted_at__isnull=False).values("member_id")
    still_in_a_workspace = WorkspaceMember.objects.filter(deleted_at__isnull=True).values("member_id")
    users = (
        User.objects.filter(id__in=deleted_from_portal, is_active=False, is_bot=False)
        .exclude(id__in=still_in_a_workspace)
        .exclude(id__in=InstanceAdmin.objects.values("user_id"))
    )
    if emails:
        users = users.filter(email__in=[email.strip().lower() for email in emails])
    return users.order_by("email")


class Command(BaseCommand):
    help = "Erase the accounts of people deleted from the portal, freeing their email addresses (dry run without --yes)"

    def add_arguments(self, parser):
        parser.add_argument("--email", action="append", default=[], help="only this address (can be repeated)")
        parser.add_argument("--yes", action="store_true", help="really erase them (otherwise only list)")

    def handle(self, *args, **options):
        users = list(deleted_accounts(options["email"]))
        if not users:
            self.stdout.write(self.style.SUCCESS("Nobody to erase: no deleted members are left in the database."))
            return

        self.stdout.write(f"{len(users)} account(s) deleted from the portal:")
        for user in users:
            self.stdout.write(f"  {user.email}")

        collector = Collector(using=DEFAULT_DB_ALIAS)
        collector.collect(users)
        removed = Counter(
            {model._meta.label: len(objects) for model, objects in collector.data.items() if model is not User}
        )
        for qs in collector.fast_deletes:
            removed[qs.model._meta.label] += qs.count()
        removed = {label: count for label, count in removed.items() if count}
        if removed:
            self.stdout.write("Removed with them:")
            for label, count in sorted(removed.items()):
                self.stdout.write(f"  {label}: {count}")

        if not options["yes"]:
            self.stdout.write(self.style.WARNING("Dry run, nothing changed. Run again with --yes to erase them."))
            return

        with transaction.atomic():
            # the memberships are soft-deleted rows the default manager hides; all_objects deletes them for real
            WorkspaceMember.all_objects.filter(member__in=users).delete()
            User.objects.filter(id__in=[user.id for user in users]).delete()
        self.stdout.write(self.style.SUCCESS(f"Erased {len(users)} account(s); their email addresses are free again."))
