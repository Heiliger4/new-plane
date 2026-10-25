"""
Point Telegram at this server's webhook (production, with a public HTTPS address):

    python manage.py telegram_webhook set https://eaglelion.example.com
    python manage.py telegram_webhook info
    python manage.py telegram_webhook delete      # back to polling (telegram_bot)
    python manage.py telegram_webhook logout-cloud  # once, before switching to a self-hosted Bot API server

Telegram then signs every call with TELEGRAM_WEBHOOK_SECRET, which the webhook checks.
"""

# Django imports
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test.utils import override_settings

# Module imports
from plane.utils.telegram.client import TelegramError, call, is_configured
from plane.utils.telegram.updates import configure_bot

WEBHOOK_PATH = "/api/telegram/webhook/"


class Command(BaseCommand):
    help = "Set, show or delete the Telegram webhook"

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["set", "info", "delete", "logout-cloud"])
        parser.add_argument("base_url", nargs="?", help="The public https:// address of this server (for set)")

    def handle(self, *args, **options):
        if not is_configured():
            raise CommandError("TELEGRAM_BOT_TOKEN isn't set")
        try:
            if options["action"] == "set":
                base_url = (options["base_url"] or "").rstrip("/")
                if not base_url.startswith("https://"):
                    raise CommandError("Give the public https:// address of this server")
                if len(settings.TELEGRAM_WEBHOOK_SECRET) < 24:
                    raise CommandError("Set TELEGRAM_WEBHOOK_SECRET to a random value of at least 24 characters")
                call(
                    "setWebhook",
                    {
                        "url": base_url + WEBHOOK_PATH,
                        "secret_token": settings.TELEGRAM_WEBHOOK_SECRET,
                        "allowed_updates": ["message", "callback_query", "my_chat_member"],
                        "drop_pending_updates": False,
                    },
                )
                configure_bot(force=True)
                self.stdout.write(f"Webhook set to {base_url}{WEBHOOK_PATH}")
            elif options["action"] == "logout-cloud":
                # Telegram's rule: log the bot out of its cloud server before a self-hosted server serves it
                with override_settings(TELEGRAM_API_BASE_URL="https://api.telegram.org"):
                    call("logOut")
                self.stdout.write(
                    "Logged out of api.telegram.org; the self-hosted Bot API server can serve the bot now"
                )
            elif options["action"] == "delete":
                call("deleteWebhook")
                self.stdout.write("Webhook deleted; run `python manage.py telegram_bot` to poll instead")
            else:
                info = call("getWebhookInfo") or {}
                self.stdout.write(
                    f"url: {info.get('url') or '(none)'} | pending: {info.get('pending_update_count')} | "
                    f"last error: {info.get('last_error_message') or '-'}"
                )
        except TelegramError as error:
            raise CommandError(f"Telegram: {error.kind} {error.description}") from None
