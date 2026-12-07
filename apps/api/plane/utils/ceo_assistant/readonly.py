"""
Read-only access to the database for the C-Suite's AI assistant.

Every query runs inside a PostgreSQL transaction opened with SET TRANSACTION READ ONLY and always rolled
back, so the database itself refuses any INSERT, UPDATE, DELETE or DDL, whatever the query says. On top of
that only a single SELECT (or WITH ... SELECT) statement is accepted, tables holding credentials and
sessions are off limits, and secret-looking columns (passwords, tokens, keys) are never returned.
"""

# Python imports
import re
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

# Django imports
from django.db import connection, transaction

MAX_ROWS = 200
STATEMENT_TIMEOUT_MS = 8000

# credentials, sessions, integrations and framework internals
BLOCKED_TABLES = {
    "accounts",
    "assistant_conversations",
    "assistant_messages",
    "assistant_rules",
    "api_tokens",
    "api_activity_logs",
    "auth_group",
    "auth_group_permissions",
    "auth_permission",
    "debug_toolbar_historyentry",
    "device_sessions",
    "devices",
    "django_celery_beat_clockedschedule",
    "django_celery_beat_crontabschedule",
    "django_celery_beat_intervalschedule",
    "django_celery_beat_periodictask",
    "django_celery_beat_periodictasks",
    "django_celery_beat_solarschedule",
    "django_content_type",
    "django_migrations",
    "django_session",
    "exporters",
    "github_comment_syncs",
    "github_issue_syncs",
    "github_repositories",
    "github_repository_syncs",
    "importers",
    "instance_configurations",
    "integrations",
    "project_member_invites",
    "sessions",
    "slack_project_syncs",
    "social_login_connections",
    "user_audit_logs",
    # authenticator secrets and recovery codes, and the keys clients decrypt API responses with
    "user_two_factors",
    "response_encryption_keys",
    "users_groups",
    "users_user_permissions",
    "webhook_logs",
    "webhooks",
    "workspace_integrations",
    "workspace_member_invites",
}

# column names that may hold secrets; they are refused in queries and stripped from results
SECRET_COLUMN = re.compile(
    r"(password|passwd|token|secret|api_?key|private_?key)|(^|_)(otp|salt|hash)(_|$)", re.IGNORECASE
)

# anything that could leave the read-only transaction or reach outside the data
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|upsert|create|alter|drop|truncate|grant|revoke|comment|copy|vacuum|analyze|"
    r"cluster|reindex|refresh|lock|listen|notify|call|do|execute|prepare|deallocate|discard|reset|set|"
    r"begin|commit|rollback|savepoint|release|start|transaction|import|load|security|owner)\b"
    r"|pg_|information_schema|lo_|dblink|current_setting|set_config"
    # functions that run SQL handed to them as a string (which would get round every check here) or turn a
    # whole row into one value (which would carry its secret columns past the column filter)
    r"|\w*_to_xml\w*|\bxml\w*|ts_stat|ts_rewrite|reg(class|proc|procedure|oper|operator|type|namespace|role)\b"
    r"|row_to_json|\bto_jsonb?\b|\bjsonb?_(agg|object_agg|build_object|build_array|populate\w*|to_record\w*)"
    r"|\brow\s*\(|\bhstore\b|\brecord\b",
    re.IGNORECASE,
)

# a table or alias right after FROM / JOIN, optionally followed by its alias
TABLE_REFERENCE = re.compile(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)(?:\s+(?:as\s+)?([a-z_][a-z0-9_]*))?", re.IGNORECASE)
CTE_DEFINITION = re.compile(r"(?:\bwith\s+(?:recursive\s+)?|,\s*)([a-z_][a-z0-9_]*)\s+as\s*\(", re.IGNORECASE)
SQL_WORDS = {
    "on",
    "where",
    "join",
    "left",
    "right",
    "inner",
    "outer",
    "full",
    "cross",
    "lateral",
    "group",
    "order",
    "limit",
    "offset",
    "having",
    "union",
    "intersect",
    "except",
    "using",
    "natural",
    "window",
    "fetch",
    "for",
}


def _whole_row_reference(code):
    """
    The name of a table or alias used as a value (e.g. `SELECT u FROM users u`), which would return the whole row,
    or None. Using it as a qualifier (`u.name`) is fine.
    """
    lowered = code.lower()
    names = set()
    for match in TABLE_REFERENCE.finditer(lowered):
        names.add(match.group(1))
        if match.group(2) and match.group(2) not in SQL_WORDS:
            names.add(match.group(2))
    defining = {match.start(1) for match in TABLE_REFERENCE.finditer(lowered)} | {
        match.start(2) for match in TABLE_REFERENCE.finditer(lowered) if match.group(2)
    }
    # common table expressions (WITH name AS (...), name AS (...)) count as tables too
    for match in CTE_DEFINITION.finditer(lowered):
        names.add(match.group(1))
        defining.add(match.start(1))
    for match in re.finditer(r"[a-z_][a-z0-9_]*", lowered):
        if match.group(0) in names and match.start() not in defining:
            # allowed only as a qualifier: name.column / name.*
            if not lowered[match.end() :].lstrip().startswith("."):
                return match.group(0)
    return None


class QueryRefused(ValueError):
    """The query was not run because it isn't a plain, safe read."""


def check_query(sql):
    """Raises QueryRefused unless `sql` is one read-only SELECT over allowed tables. Returns the cleaned SQL."""
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        raise QueryRefused("The query is empty.")
    # comments could hide anything
    if "--" in cleaned or "/*" in cleaned:
        raise QueryRefused("Comments aren't allowed in queries.")
    if ";" in cleaned:
        raise QueryRefused("Only one statement is allowed.")
    if not re.match(r"^(select|with)\b", cleaned, re.IGNORECASE):
        raise QueryRefused("Only SELECT queries are allowed.")
    # look at the query without its string literals, so a value like 'update' isn't mistaken for a keyword
    code = re.sub(r"'(?:[^']|'')*'", "''", cleaned)
    match = FORBIDDEN.search(code)
    if match:
        raise QueryRefused(f"'{match.group(0)}' isn't allowed: the assistant can only read data.")
    whole_row = _whole_row_reference(code)
    if whole_row:
        raise QueryRefused(f"Select columns of {whole_row} by name (like {whole_row}.name), not the whole row.")
    words = set(re.findall(r"[a-z_][a-z0-9_]*", code.lower()))
    blocked = sorted(words & BLOCKED_TABLES)
    if blocked:
        raise QueryRefused(f"These tables aren't available: {', '.join(blocked)}.")
    secret = sorted(word for word in words if SECRET_COLUMN.search(word))
    if secret:
        raise QueryRefused(f"These columns aren't available: {', '.join(secret)}.")
    return cleaned


def _plain(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (bytes, memoryview)):
        return "<binary>"
    return value


# tables the assistant may read, and how each is limited to one workspace
_scope_cache = {}


def _scopes():
    """{table: SQL condition template} for every readable table; {ws} is the workspace id."""
    if "scopes" in _scope_cache:
        return _scope_cache["scopes"]
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = 'workspace_id'"
        )
        with_workspace = {row[0] for row in cursor.fetchall()}
        cursor.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
        )
        tables = {row[0] for row in cursor.fetchall()}
    scopes = {table: "workspace_id = '{ws}'" for table in with_workspace & tables}
    scopes["workspaces"] = "id = '{ws}'"
    # the stored plan status (a materialized view, so the catalogue queries above don't list it)
    scopes["project_plan_status"] = "workspace_id = '{ws}'"
    scopes["users"] = (
        "id IN (SELECT member_id FROM public.workspace_members WHERE workspace_id = '{ws}' AND deleted_at IS NULL)"
    )
    scopes = {table: condition for table, condition in scopes.items() if table not in BLOCKED_TABLES}
    _scope_cache["scopes"] = scopes
    return scopes


def _scoped_tables(code, workspace_id):
    """
    The readable tables the query mentions, each to be replaced by a view of this workspace's rows only. Tables
    that can't be tied to a workspace are refused.
    """
    words = set(re.findall(r"[a-z_][a-z0-9_]*", code.lower()))
    if "public" in words:
        raise QueryRefused("Refer to tables by name only (no schema).")
    with connection.cursor() as cursor:
        # every relation in the schema (tables, views and materialized views): one the query names is either
        # shadowed by its workspace's rows or refused, never read whole
        cursor.execute(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')"
        )
        all_tables = {row[0] for row in cursor.fetchall()}
    mentioned = words & all_tables
    scopes = _scopes()
    unscoped = sorted(table for table in mentioned if table not in scopes)
    if unscoped:
        raise QueryRefused(f"These tables aren't available: {', '.join(unscoped)}.")
    return {table: scopes[table].format(ws=workspace_id) for table in mentioned}


def run_readonly_query(sql, workspace_id, max_rows=MAX_ROWS):
    """
    Run one SELECT over one workspace's data, in a read-only transaction that is always rolled back.

    Every table the query names is shadowed by a temporary view holding only this workspace's rows (temporary
    relations are looked up before the public schema), so other workspaces' data can't be reached, whatever the
    query says. Returns {"columns": [...], "rows": [[...]], "row_count": n, "truncated": bool}.
    """
    workspace_id = str(UUID(str(workspace_id)))  # a real UUID, safe to put in the view definitions
    cleaned = check_query(sql)
    views = _scoped_tables(re.sub(r"'(?:[^']|'')*'", "''", cleaned), workspace_id)
    with transaction.atomic():
        with connection.cursor() as cursor:
            for table, condition in views.items():
                # table names come from the database catalogue and the condition holds only the validated UUID
                # (raw SQL by design: reviewed, see above)
                # nosemgrep
                cursor.execute(
                    f'CREATE TEMPORARY VIEW "{table}" AS SELECT * FROM public."{table}" WHERE {condition}'  # nosec B608
                )
            # the database refuses every write from here on, and long queries are stopped
            cursor.execute("SET TRANSACTION READ ONLY")
            # STATEMENT_TIMEOUT_MS is a constant number, not input
            # nosemgrep
            cursor.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
            cursor.execute(cleaned)
            columns = [column.name for column in cursor.description or []]
            rows = cursor.fetchmany(max_rows + 1)
        # rolling back also drops the temporary views
        transaction.set_rollback(True)
    keep = [index for index, name in enumerate(columns) if not SECRET_COLUMN.search(name)]
    return {
        "columns": [columns[index] for index in keep],
        "rows": [[_plain(row[index]) for index in keep] for row in rows[:max_rows]],
        "row_count": min(len(rows), max_rows),
        "truncated": len(rows) > max_rows,
    }


def list_tables():
    """The tables the assistant may read (row counts are left out: they would cover every workspace)."""
    return [{"table": name} for name in sorted(_scopes())]


def describe_table(table):
    """Columns of one readable table (secret-looking columns left out)."""
    if table in BLOCKED_TABLES or table not in _scopes():
        raise QueryRefused(f"The table {table} isn't available.")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
            [table],
        )
        columns = cursor.fetchall()
        if not columns:
            # a materialized view: its columns are only in the system catalogue
            cursor.execute(
                "SELECT a.attname, format_type(a.atttypid, a.atttypmod), NOT a.attnotnull FROM pg_attribute a "
                "JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname = %s AND c.relkind = 'm' AND a.attnum > 0 "
                "AND NOT a.attisdropped ORDER BY a.attnum",
                [table],
            )
            columns = [(name, kind, "YES" if nullable else "NO") for name, kind, nullable in cursor.fetchall()]
    if not columns:
        raise QueryRefused(f"There is no table called {table}.")
    return [
        {"column": name, "type": kind, "nullable": nullable == "YES"}
        for name, kind, nullable in columns
        if not SECRET_COLUMN.search(name)
    ]
