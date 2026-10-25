"""
Telegram's webhook: where Telegram posts what people send the bot (see plane.utils.telegram.updates). Telegram signs
each call with the secret given when the webhook was set (X-Telegram-Bot-Api-Secret-Token); anything else is refused.
"""

# Python imports
import hmac
import json
import logging

# Django imports
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

# Module imports
from plane.utils.telegram.updates import handle_update

logger = logging.getLogger("plane.worker")

MAX_BODY_BYTES = 256 * 1024


@method_decorator(csrf_exempt, name="dispatch")
class TelegramWebhookEndpoint(View):
    def post(self, request):
        secret = settings.TELEGRAM_WEBHOOK_SECRET
        if not settings.TELEGRAM_BOT_TOKEN or not secret:
            return HttpResponse(status=404)
        given = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(given.encode(), secret.encode()):
            return HttpResponse(status=403)
        if len(request.body) > MAX_BODY_BYTES:
            return HttpResponse(status=413)
        try:
            update = json.loads(request.body)
        except ValueError:
            return HttpResponse(status=400)
        if not isinstance(update, dict):
            return HttpResponse(status=400)
        from plane.bgtasks.telegram_task import send_telegram_reply

        try:
            for action in handle_update(update):
                send_telegram_reply.delay(action)
        except Exception as error:
            # answer 200 anyway: Telegram would otherwise redeliver an update that fails the same way
            logger.error("Telegram update not handled: %s", error.__class__.__name__)
        return JsonResponse({"ok": True})
