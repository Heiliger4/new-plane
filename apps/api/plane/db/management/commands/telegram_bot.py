"""
Run the Telegram bot by polling Telegram for updates, for setups Telegram can't reach with a webhook (local
development, private networks):

    python manage.py telegram_bot

With a public HTTPS address, use the webhook instead (python manage.py telegram_webhook set <url>); Telegram doesn't
allow both at once.
"""

# Python imports
import time

# Django imports
from django.core.cache import cache
from django.core.management.base import BaseCommand

# Module imports
from plane.utils.telegram.client import TelegramError, call, is_configured
from plane.utils.telegram.updates import configure_bot, handle_update

POLL_SECONDS = 25
MAX_BACKOFF_SECONDS = 300
OFFSET_KEY = "telegram:poll-offset"


class Command(BaseCommand):
    help = "Run the Telegram bot by long polling (development or private networks)"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Handle what is waiting, then stop")

    def handle(self, *args, **options):
        if not is_configured():
            self.stdout.write("TELEGRAM_BOT_TOKEN isn't set; the Telegram bot is off.")
            return
        from plane.bgtasks.telegram_task import send_telegram_reply

        self.stdout.write("Telegram bot polling for updates")
        backoff = 5
        while True:
            offset = cache.get(OFFSET_KEY)
            # the bot's menu and descriptions, once Telegram can be reached (then once a day)
            configure_bot()
            try:
                updates = call(
                    "getUpdates",
                    {
                        "offset": offset,
                        "timeout": 0 if options["once"] else POLL_SECONDS,
                        "allowed_updates": ["message", "callback_query", "my_chat_member"],
                    },
                    timeout=POLL_SECONDS + 10,
                )
                backoff = 5
            except TelegramError as error:
                if options["once"]:
                    self.stderr.write(f"Telegram not reachable ({error.kind})")
                    return
                # Telegram unreachable or a webhook is set: wait longer each time, up to five minutes
                self.stderr.write(f"Telegram not reachable ({error.kind}); retrying in {backoff} s")
                time.sleep(error.retry_after or backoff)
                backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)
                continue
            for update in updates or []:
                try:
                    for action in handle_update(update):
                        send_telegram_reply.delay(action)
                except Exception as error:  # one bad update mustn't stop the bot
                    self.stderr.write(f"Update not handled: {error.__class__.__name__}")
                cache.set(OFFSET_KEY, update["update_id"] + 1, None)
            if options["once"]:
                return
