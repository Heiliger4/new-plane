# Django imports
from django.core.management.base import BaseCommand

# Module imports
from plane.db.models import User
from plane.settings.storage import S3Storage

from seed.lib.profile_pictures import PortraitPicker, give_picture, has_generated_or_no_avatar


class Command(BaseCommand):
    help = (
        "Give every account a profile photo (free Unsplash portraits; a drawn face when offline). People who "
        "uploaded their own picture keep it, generated ones are replaced. Use --all to replace every picture."
    )

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="Also replace pictures people uploaded themselves.")

    def handle(self, *args, **options):
        storage = S3Storage()
        picker = PortraitPicker()
        counts = {"photo": 0, "drawn": 0, "kept": 0, "failed": 0}
        for user in User.objects.filter(is_bot=False).select_related("avatar_asset").order_by("date_joined"):
            if not options["all"] and not has_generated_or_no_avatar(user):
                counts["kept"] += 1
                continue
            result = give_picture(user, storage, picker.pick(user))
            if result is None:
                counts["failed"] += 1
                self.stderr.write(self.style.WARNING(f"  Could not upload a picture for {user.email}."))
            else:
                counts[result] += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Profile pictures: {counts['photo']} photos, {counts['drawn']} drawn, "
                f"{counts['kept']} kept, {counts['failed']} failed."
            )
        )
