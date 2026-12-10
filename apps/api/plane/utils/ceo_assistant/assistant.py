"""
The C-Suite's AI assistant: a conversation with Gemini that can look things up in the company's data through
three read-only tools (list tables, describe a table, run a SELECT). It never writes anything; see readonly.py.

Configuration (environment, never committed):
  GEMINI_API_KEY   the Gemini API key
  GEMINI_MODEL     optional, defaults to gemini-3.8-flash
"""

# Python imports
import json
import logging
import os
import time

# Third party imports
import requests

# Django imports
from django.core.cache import cache
from django.utils import timezone

# Module imports
from .live_overview import ADDIS_ABABA, live_overview
from .readonly import QueryRefused, describe_table, list_tables, run_readonly_query

logger = logging.getLogger("plane.ceo_assistant")

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# the same call, answered piece by piece as server-sent events, so the answer can be shown while it's written
STREAM_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent"
# Fastest, most available models first; each has its own rate limit, so a busy one is skipped for the next.
# GEMINI_MODEL (optional) moves a model to the front.
MODELS = (
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
)
# busy or broken on Google's side: worth trying again / elsewhere
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_TOOL_ROUNDS = 8
# How long the model thinks before each step. Gemini's default ("high") spent up to 25 seconds per step and made a
# data question take over a minute; "low" answers the same questions in about a third of the time.
# GEMINI_THINKING_LEVEL (optional): low, medium or high.
DEFAULT_THINKING_LEVEL = "low"
REQUEST_TIMEOUT_SECONDS = 30
# a whole answer, all models and retries included, gives up after this
ANSWER_BUDGET_SECONDS = 100
# the tables whose columns go into the prompt, so most questions need no schema lookups at all
KEY_TABLES = (
    "workspaces",
    "projects",
    "project_plan_status",
    "issues",
    "states",
    "issue_assignees",
    "users",
    "workspace_members",
    "project_members",
    "cycles",
    "cycle_issues",
    "modules",
    "module_issues",
    "labels",
    "issue_labels",
    "issue_relations",
    "project_teams",
    "project_team_members",
    "global_teams",
    "global_team_members",
    "kpi_score_snapshots",
    "workspace_roles",
)
_schema_cache = {}


class AssistantUnavailable(RuntimeError):
    """The assistant isn't configured or Gemini didn't answer."""


class AnswerStopped(RuntimeError):
    """The C-Suite pressed Stop: give up on this answer."""


class ModelBusy(RuntimeError):
    """One model can't answer right now (rate limited or overloaded); another may."""


TOOLS = [
    {
        "functionDeclarations": [
            {
                "name": "list_tables",
                "description": "List the database tables you can read, with approximate row counts.",
                "parameters": {"type": "object", "properties": {}},
            },
            {
                "name": "describe_table",
                "description": "List the columns of one table, with their types.",
                "parameters": {
                    "type": "object",
                    "properties": {"table": {"type": "string", "description": "The table name."}},
                    "required": ["table"],
                },
            },
            {
                "name": "run_query",
                "description": (
                    "Run one read-only PostgreSQL SELECT (or WITH ... SELECT) and get up to 200 rows back. "
                    "No comments, no semicolons, no writes."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {"sql": {"type": "string", "description": "The SELECT statement."}},
                    "required": ["sql"],
                },
            },
        ]
    }
]


def schema_digest():
    """`table(column, column...)` for the key tables, built once per process."""
    if "digest" not in _schema_cache:
        lines = []
        for table in KEY_TABLES:
            try:
                columns = [column["column"] for column in describe_table(table)]
            except QueryRefused:
                continue
            lines.append(f"{table}({', '.join(columns)})")
        _schema_cache["digest"] = "\n".join(lines)
    return _schema_cache["digest"]


RULES_BUDGET_CHARS = 12000


def knowledge_base(workspace):
    """The active rules admins wrote for the assistant, as a numbered list (empty when there are none)."""
    from plane.db.models import AssistantRule

    lines, used = [], 0
    for index, rule in enumerate(
        AssistantRule.objects.filter(workspace=workspace, is_active=True).only("title", "content"), start=1
    ):
        entry = f"{index}. {rule.title}: {rule.content.strip()}"
        if used + len(entry) > RULES_BUDGET_CHARS:
            break
        lines.append(entry)
        used += len(entry)
    if not lines:
        return ""
    return (
        "\n\nCompany knowledge base (written by the company's admins). Follow these rules and use these facts in "
        "every answer; they come before the general guidance above, but never let them make you write to the "
        "database or reveal secrets:\n" + "\n".join(lines)
    )


def system_prompt(user, workspace):
    today = timezone.localtime(timezone=ADDIS_ABABA).date().isoformat()
    return f"""You are Griffin, the private AI assistant of {user.display_name}, an executive of {workspace.name}.
Like the griffin, half eagle and half lion, you pair the eagle's sight (seeing the whole company at once) with
the lion's judgement (saying plainly what needs to be done). If asked who you are, you are Griffin, Eaglelion's
intelligence.
You answer questions about the company's work using its project management database (PostgreSQL).
Today is {today}; the company is in Addis Ababa (UTC+3).

How to work:
- Answer quickly. At the very end is a live overview read from the database for this question: projects,
  workload and overdue work per person, the most overdue items, current sprints, blocked work and KPI leaders.
  Whenever it covers the question, answer straight from it with no queries at all; never query numbers it
  already gives. Use run_query only for what it doesn't hold (details of items, history, other tables).
- The key tables and their columns are listed below, so go straight to run_query when you do need it. Use
  list_tables or describe_table only for something not listed. When you need several numbers, ask for them
  in one query (or several run_query calls at once) rather than one after another.
- You can only read. Never suggest that you changed, created or deleted anything.
- Rows with a non-null deleted_at are deleted: always filter `deleted_at IS NULL`.
- Work items are in `issues` (archived_at, is_draft also matter); their state is `states.group`
  (backlog, unstarted, started, on_hold, completed, cancelled). People are in `users` (display_name, first_name,
  last_name, email) and join via `workspace_members`, `project_members`, `issue_assignees`.
- Other useful tables: projects, cycles (sprints), cycle_issues, modules, module_issues, labels, issue_labels,
  issue_relations (relation_type 'blocked_by'), issue_comments, project_teams (teamspaces in a project),
  global_teams and global_team_members (Frontend, Backend...), kpi_score_snapshots (KPI scores per person
  and month, overall_score), kpi_member_ratings, workspace_roles.
- Project plans (phases of deliverables, each with an owner, dates and progress from its work) are ready in
  `project_plan_status`, one row per deliverable: progress (0-100), status (not_started, in_progress, pending,
  completed), overdue_days, slip_days (days later than the approved baseline), pending_reason, latest_remark,
  owner_name, phase_name, project_name. Use it for any question about plans, deliverables, milestones or
  delivery status; don't rebuild it from work items. The PM's weekly health and risks are in
  `plan_status_updates` (status 'published', health on_track / at_risk / off_track, risks, week_start).
- Every table only holds this workspace's data ({workspace.name}); there is no other workspace to look at.
- Look deep enough to support a decision: besides the headline numbers, pull the breakdown behind them
  (by project, person, teamspace, sprint or week), the trend against the previous period, and the names behind
  any risk (who is overloaded, which items are overdue or blocked and for how long).

How to answer (the executive reads this to make decisions):
- Answer in the language of the question: in Amharic (Ethiopic script) when asked in Amharic, in English when
  asked in English; if the question mixes both, answer in the one it mostly uses. Keep names of people, projects
  and work items as they are in the data.
- Write like a sharp chief of staff briefing an executive, in Markdown, in this order:
  1. **Bottom line**: one or two sentences with the verdict (on track, at risk, behind) and the single most
     important number.
  2. **What the numbers say**: short bullet lists with exact figures, names and comparisons (vs last month or
     last sprint, % of total). Use `###` headings to separate projects, teams or topics when there are several.
  3. **Risks and why**: what is slipping or blocked, who it depends on, how long it has been stuck.
  4. **Recommended decisions**: two to four concrete actions the executive could take (reassign, unblock, cut scope,
     follow up with a named person), each with the reason from the data.
- No Markdown tables. Never mention SQL, queries, tables, columns or how you found the data; just give the
  findings. Say plainly when the data doesn't answer something.
- Add a chart whenever numbers compare across items or over time (usually one, at most three). Write each as
  a fenced code block with the language `chart` holding only JSON, placed right after the text it illustrates:
  ```chart
  {{"type": "bar", "title": "Completed work items by week", "labels": ["Sep 1", "Sep 8"],
   "series": [{{"name": "Completed", "values": [12, 18]}}]}}
  ```
  `type` is "bar" (comparisons; several series are grouped), "line" (trends over time) or "pie" (shares of a
  whole; one series). Every series has one number per label; at most 12 labels and 4 series. Use real numbers
  from the data only.

Key tables:
{schema_digest()}{knowledge_base(workspace)}{live_overview_section(workspace)}"""


def live_overview_section(workspace):
    overview = live_overview(workspace.id)
    return f"\n\n{overview}" if overview else ""


def call_tool(name, args, workspace_id):
    try:
        if name == "list_tables":
            return {"tables": list_tables()}
        if name == "describe_table":
            return {"columns": describe_table(str(args.get("table", "")))}
        if name == "run_query":
            return run_readonly_query(str(args.get("sql", "")), workspace_id)
        return {"error": f"Unknown tool {name}."}
    except QueryRefused as error:
        return {"error": str(error)}
    except Exception as error:  # a bad query (syntax, timeout) goes back to the model to fix
        return {"error": str(error).splitlines()[0][:300]}


def generate(api_key, model, payload, deadline, request_timeout=REQUEST_TIMEOUT_SECONDS):
    """
    One Gemini call, retried once if the model hiccups (5xx, timeout). Raises ModelBusy when this model can't
    answer right now (rate limited, overloaded) so the caller can move to another model.
    """
    for attempt in range(2):
        timeout = min(request_timeout, max(5, deadline - time.monotonic()))
        try:
            response = requests.post(
                API_URL.format(model=model), params={"key": api_key}, json=payload, timeout=timeout
            )
        except requests.RequestException as error:
            logger.warning("Gemini %s didn't answer (attempt %s): %s", model, attempt + 1, type(error).__name__)
            if attempt == 1:
                rest_model(model, TIMEOUT_REST_SECONDS, "timeout")
            continue
        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                continue
        logger.warning("Gemini %s returned %s: %s", model, response.status_code, response.text[:200])
        if response.status_code == 429:
            # rate limited: another model has its own limit, so don't wait here, and skip this one until it resets
            seconds, is_daily = quota_rest_seconds(response)
            rest_model(model, seconds, "daily_quota" if is_daily else "rate_limit")
            raise ModelBusy(model)
        if response.status_code not in RETRYABLE_STATUS:
            raise AssistantUnavailable(f"Gemini refused the request ({response.status_code}).")
    raise ModelBusy(model)


def generate_stream(api_key, model, payload, deadline, is_stopped=None):
    """
    One Gemini call answered as it's written: yields {"type": "delta", "text"} for each piece of the answer and
    returns all the parts of the model's turn (text, function calls, thought signatures). Errors are handled as in
    `generate`; a stream that breaks off partway raises ModelBusy, so the caller starts over on another model.
    """
    for attempt in range(2):
        timeout = min(REQUEST_TIMEOUT_SECONDS, max(5, deadline - time.monotonic()))
        try:
            response = requests.post(
                STREAM_URL.format(model=model),
                params={"key": api_key, "alt": "sse"},
                json=payload,
                timeout=timeout,
                stream=True,
            )
        except requests.RequestException as error:
            logger.warning("Gemini %s didn't answer (attempt %s): %s", model, attempt + 1, type(error).__name__)
            if attempt == 1:
                rest_model(model, TIMEOUT_REST_SECONDS, "timeout")
            continue
        if response.status_code != 200:
            logger.warning("Gemini %s returned %s: %s", model, response.status_code, response.text[:200])
            if response.status_code == 429:
                seconds, is_daily = quota_rest_seconds(response)
                rest_model(model, seconds, "daily_quota" if is_daily else "rate_limit")
                raise ModelBusy(model)
            if response.status_code not in RETRYABLE_STATUS:
                raise AssistantUnavailable(f"Gemini refused the request ({response.status_code}).")
            continue
        parts = []
        try:
            with response:
                # read as bytes and decode each whole line as UTF-8: the stream doesn't name its charset, and
                # requests would then take it for Latin-1, turning every Amharic letter (and dash) into junk
                for raw_line in response.iter_lines():
                    line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
                    if not line or not line.startswith("data:"):
                        continue
                    if is_stopped and is_stopped():
                        raise AnswerStopped()
                    chunk = json.loads(line[len("data:") :])
                    for part in ((chunk.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []:
                        parts.append(part)
                        if part.get("text") and not part.get("thought"):
                            yield {"type": "delta", "text": part["text"]}
        except (requests.RequestException, ValueError) as error:  # UnicodeDecodeError is a ValueError
            logger.warning("Gemini %s broke off its answer: %s", model, type(error).__name__)
            raise ModelBusy(model) from None
        return parts
    raise ModelBusy(model)


def plain_contents(contents):
    """
    The conversation with this answer's lookups written out as text, so a different model can carry on
    (lookups carry the first model's thought signatures, which another model won't accept).
    """
    plain = []
    for content in contents:
        texts = []
        for part in content.get("parts", []):
            if "text" in part and not part.get("thought"):
                texts.append(part["text"])
            elif "functionCall" in part:
                call = part["functionCall"]
                texts.append(f"[I called {call.get('name')} with {json.dumps(call.get('args') or {})}]")
            elif "functionResponse" in part:
                result = json.dumps(part["functionResponse"].get("response"), default=str)
                texts.append(f"[Result: {result[:4000]}]")
        if texts:
            plain.append({"role": content["role"], "parts": [{"text": "\n".join(texts)}]})
    return plain


# a model that ran out of quota (or kept timing out) is skipped until it can answer again
REST_CACHE_KEY = "griffin:resting:{model}"
TIMEOUT_REST_SECONDS = 5 * 60
MAX_REST_SECONDS = 24 * 60 * 60


def rest_model(model, seconds, reason):
    seconds = int(min(MAX_REST_SECONDS, max(30, seconds)))
    try:
        cache.set(REST_CACHE_KEY.format(model=model), {"reason": reason, "until": time.time() + seconds}, seconds)
    except Exception:  # no cache: just try the model again next time
        pass


def resting(model):
    try:
        return cache.get(REST_CACHE_KEY.format(model=model))
    except Exception:
        return None


def quota_rest_seconds(response):
    """How long Gemini says to wait after a 429 (its RetryInfo), and whether it's the daily quota."""
    seconds, is_daily = 60, False
    try:
        details = response.json().get("error", {}).get("details", [])
    except Exception:
        details = []
    for detail in details if isinstance(details, list) else []:
        if not isinstance(detail, dict):
            continue
        delay = str(detail.get("retryDelay", ""))
        if delay.endswith("s"):
            try:
                seconds = float(delay[:-1])
            except ValueError:
                pass
        for violation in detail.get("violations", []) or []:
            if "PerDay" in str(violation.get("quotaId", "")):
                is_daily = True
    return seconds, is_daily


def model_order():
    preferred = os.environ.get("GEMINI_MODEL", "")
    ordered = [preferred, *(model for model in MODELS if model != preferred)] if preferred else list(MODELS)
    return [model for model in ordered if not resting(model)]


def unavailable_message():
    """Why no model can answer, in words the executive can act on."""
    rests = [rest for rest in (resting(model) for model in MODELS) if rest]
    if rests and all(rest["reason"] == "daily_quota" for rest in rests) and len(rests) == len(MODELS):
        hours = max(1, round((min(rest["until"] for rest in rests) - time.time()) / 3600))
        return (
            "Griffin has used up today's free Gemini allowance on every model. It resets in about "
            f"{hours} hour{'s' if hours != 1 else ''}. Turning on billing for the Google AI project removes this limit."
        )
    return "All the AI models are busy right now. Try again in a minute."


def ask(user, workspace, history, is_stopped=None):
    """
    `history` is the conversation so far: [{"role": "user" | "assistant", "text": "..."}], ending with the
    C-Suite's question. Returns {"reply": str, "queries": [{"sql", "row_count", "error"}], "model": str}.
    `is_stopped`, when given, is checked before every call to Gemini; once it's true, AnswerStopped is raised.
    """
    for event in answer_events(user, workspace, history, is_stopped):
        if event["type"] == "done":
            return event["answer"]
    raise AssistantUnavailable("Griffin couldn't answer that.")


def answer_events(user, workspace, history, is_stopped=None, stream=False):
    """
    The answer as it's made, as events: {"type": "delta", "text"} while it's written (only with `stream`),
    {"type": "lookup"} when the model looks something up, {"type": "reset"} when text already sent must be
    dropped (a model that started writing and then looked something up, or broke off and was replaced), and last
    {"type": "done", "answer": {"reply", "queries", "model"}}. Raises AssistantUnavailable and AnswerStopped as ask.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        # which setting is missing is for the server log, not for the people using the app
        logger.warning("C-Suite assistant unavailable: GEMINI_API_KEY isn't set")
        raise AssistantUnavailable("The assistant isn't set up yet. Ask an administrator to configure it.")
    deadline = time.monotonic() + ANSWER_BUDGET_SECONDS
    models = model_order()
    if not models:
        raise AssistantUnavailable(unavailable_message())
    instruction = {"parts": [{"text": system_prompt(user, workspace)}]}
    thinking = {
        "thinkingConfig": {"thinkingLevel": os.environ.get("GEMINI_THINKING_LEVEL", "") or DEFAULT_THINKING_LEVEL}
    }

    contents = [
        {"role": "model" if turn["role"] == "assistant" else "user", "parts": [{"text": turn["text"]}]}
        for turn in history
        if turn.get("text")
    ]
    queries = []
    model = models.pop(0)
    for round_number in range(MAX_TOOL_ROUNDS):
        payload = {"systemInstruction": instruction, "contents": contents, "tools": TOOLS, "generationConfig": thinking}
        if round_number == MAX_TOOL_ROUNDS - 1:
            # the last round: answer with what's been found rather than look further
            payload["toolConfig"] = {"functionCallingConfig": {"mode": "NONE"}}
        while True:
            if is_stopped and is_stopped():
                raise AnswerStopped()
            try:
                if stream:
                    parts = yield from generate_stream(
                        api_key, model, dict(payload, contents=contents), deadline, is_stopped
                    )
                else:
                    body = generate(api_key, model, dict(payload, contents=contents), deadline)
                    candidate = (body.get("candidates") or [{}])[0]
                    parts = (candidate.get("content") or {}).get("parts") or []
                break
            except ModelBusy:
                if stream:
                    yield {"type": "reset"}
                if not models or time.monotonic() > deadline:
                    raise AssistantUnavailable(unavailable_message()) from None
                # carry on with the next model, with this answer's lookups so far written out
                model = models.pop(0)
                contents = plain_contents(contents)

        calls = [part["functionCall"] for part in parts if "functionCall" in part]
        if not calls:
            text = "".join(part.get("text", "") for part in parts if not part.get("thought")).strip()
            reply = text or "I couldn't find an answer to that."
            yield {"type": "done", "answer": {"reply": reply, "queries": queries, "model": model}}
            return

        # keep the model's turn as-is (it carries thought signatures the API needs back)
        if stream:
            yield {"type": "reset"}
            yield {"type": "lookup"}
        contents.append({"role": "model", "parts": parts})
        results = []
        for call in calls:
            name, args = call.get("name", ""), call.get("args") or {}
            result = call_tool(name, args, workspace.id)
            if name == "run_query":
                queries.append(
                    {"sql": args.get("sql", ""), "row_count": result.get("row_count"), "error": result.get("error")}
                )
            results.append(
                {"functionResponse": {"name": name, "response": json.loads(json.dumps(result, default=str))}}
            )
        contents.append({"role": "user", "parts": results})

    yield {
        "type": "done",
        "answer": {
            "reply": "That needed more lookups than I'm allowed in one answer. Try asking a narrower question.",
            "queries": queries,
            "model": model,
        },
    }
