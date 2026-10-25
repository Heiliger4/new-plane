# Telegram mention notifications

People connect their Telegram account in **Profile settings → Notifications → Connect to Telegram** and then get a
Telegram message whenever someone mentions them: in work item comments and descriptions, pages, and teamspace
discussions. Workspace admins see each member's connection in **Workspace settings → Members** (Telegram column) and
can disconnect it from the member's menu (**Disconnect Telegram**), for example when someone leaves.

## Setup

1. Create a bot with [@BotFather](https://t.me/BotFather) and keep its token secret.
2. Set, in `apps/api/.env` (never in the repository):

   ```
   TELEGRAM_BOT_TOKEN=<token from BotFather>
   TELEGRAM_BOT_USERNAME=<bot username, without @>
   TELEGRAM_WEBHOOK_SECRET=<random, e.g. python -c "import secrets; print(secrets.token_urlsafe(32))">
   ```

3. Let the bot receive what people send it, one of:
   - **Production (public HTTPS address):** `python manage.py telegram_webhook set https://your-domain` (check with
     `python manage.py telegram_webhook info`). Telegram signs each call with `TELEGRAM_WEBHOOK_SECRET`; other calls are
     refused.
   - **Development or a private network:** `python manage.py telegram_bot` (polling; `docs/scripts/run.sh` starts it).
     Telegram allows only one of the two: `telegram_webhook delete` before polling.

### Networks that block api.telegram.org (no VPN needed)

Some networks block only `api.telegram.org` while Telegram itself works. Run Telegram's official Bot API server
yourself (`infrastructure/docker/telegram-bot-api`, built from a pinned commit of github.com/tdlib/telegram-bot-api): it talks to
Telegram's data centres directly, the way the Telegram apps do. Nobody needs a VPN, neither the server nor the users.

1. Get an `api_id` and `api_hash` at https://my.telegram.org → API development tools (any app name).
2. Add to `apps/api/.env`: `TELEGRAM_API_ID=…`, `TELEGRAM_API_HASH=…` and
   `TELEGRAM_API_BASE_URL=http://127.0.0.1:8081` (in Docker: `http://telegram-bot-api:8081`).
3. Build it once: `docker build -t eaglelion-telegram-bot-api:local infrastructure/docker/telegram-bot-api` (or
   `docker compose --profile telegram up -d telegram-bot-api`). `docs/scripts/run.sh` starts it when the id is set.
4. Once, with access to api.telegram.org (e.g. a VPN for one minute): `python manage.py telegram_webhook logout-cloud`.
   Telegram requires this before a bot is served by your own server.

The server has no authentication of its own: it is only published on localhost / the internal Docker network.
Alternatively set `HTTPS_PROXY` for the API and its Celery workers.

## How linking works

"Connect to Telegram" creates a random single-use link, valid 10 minutes and bound to the signed-in person (only a
hash is stored). It opens `t.me/<bot>?start=<token>`; pressing **Start** makes Telegram send the bot `/start <token>`
from that Telegram account, with its user id and chat id. No one types an id, and a Telegram account can be connected
to only one Eaglelion account at a time. Asking for a new link, connecting or disconnecting voids the earlier link.

In Telegram: `/status` shows the connected account, `/disconnect` unlinks it. Blocking the bot unlinks it too.

## Delivery

- One message per mention: who mentioned you, where (work item, page, teamspace discussion), the text around the
  mention and a link. Content is escaped; bot tokens, chat ids and link tokens are never shown or logged.
- Admins choose what goes to Telegram per kind of event (Workspace settings → Notifications, Telegram column):
  mentions by default. Each person's own (admin-managed) settings apply too.
- Sent by Celery (`plane.bgtasks.telegram_task`). The connection is checked when the message is sent, so nothing reaches
  a disconnected account, even if it was queued before. Each mention event is sent once. Network errors, Telegram
  server errors and rate limits are retried (5 times, growing waits); a blocked bot closes the connection. In-app and
  email notifications never depend on Telegram.

## Disconnecting and offboarding

| Who / when                                        | Result                                                        |
| ------------------------------------------------- | ------------------------------------------------------------- |
| The person (profile settings, or `/disconnect`)   | Disconnected                                                  |
| A workspace admin (Members → Disconnect Telegram) | Disconnected by admin; audit log: admin, member, time, action |
| Removed from their last workspace                 | Disconnected (offboarded)                                     |
| Account deactivated                               | Disconnected (account deactivated)                            |
| Blocked the bot                                   | Disconnected (bot blocked)                                    |

Disconnecting forgets the chat id at once and voids pending links; the Eaglelion account and its data are untouched.
Admin actions are restricted to workspace admins and enforced by the API.
