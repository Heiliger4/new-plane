"""
Export a Postman collection (v2.1) of the whole backend API, generated from the URL configuration so it always
matches the code:

    python manage.py export_postman_collection --out ../../docs/api/postman

Writes Eaglelion-API.postman_collection.json and Eaglelion-Local.postman_environment.json. Every route becomes a
request (one per HTTP method the view handles), grouped by area, with path variables wired to environment variables
and the view's docstring as its description.
"""

# Python imports
import inspect
import json
import re
import uuid
from pathlib import Path

# Django imports
from django.core.management.base import BaseCommand
from django.urls import URLPattern, URLResolver, get_resolver

METHODS = ("get", "post", "put", "patch", "delete")
COLLECTION_ID = "8f0c4d4e-5c1a-4f5e-9a7d-0c4e1b2a9e10"

AREAS = [
    # (path prefix, folder name, description, auth)
    (
        "api/v1/",
        "Public API v1 (API key)",
        "Integrations and scripts. Authenticate with an API key (X-Api-Key): "
        "Profile settings > API tokens; put it in the apiKey environment variable.",
        "apikey",
    ),
    ("api/public/", "Public spaces", "Published projects (no sign-in for reading).", "cookie"),
    (
        "api/instances/",
        "Super Admin (instance admin)",
        "Instance administration. Sign in with Authentication > "
        "Super Admin sign-in first (short sessions, 15 minutes by default).",
        "cookie",
    ),
    (
        "api/",
        "App API (signed-in session)",
        "What the web app uses. Run Getting started (CSRF token, sign in, "
        "two-factor if required) first; Postman keeps the session cookie.",
        "cookie",
    ),
    (
        "auth/",
        "Authentication",
        "Sign-in, sign-up, password reset, OAuth. Form posts: get a CSRF token first.",
        "cookie",
    ),
]

VARIABLES = {
    "slug": "workspaceSlug",
    "project_id": "projectId",
    "issue_id": "issueId",
    "cycle_id": "cycleId",
    "module_id": "moduleId",
    "page_id": "pageId",
    "team_id": "teamspaceId",
    "teamspace_id": "teamspaceId",
    "user_id": "userId",
    "anchor": "anchor",
    "key_id": "responseKeyId",
}

# the collection's post-response script
# (security/tools/postman-decrypt-response.js is the same script on its own)
POSTMAN_DECRYPT_SCRIPT = """// Postman "Post-response" script: decrypts responses sent with X-Encrypt-Response: true.
// Put it on the collection (Scripts > Post-response) and store your key in the environment variable
// `responseEncryptionKey` (the base64 key from POST /api/users/me/response-encryption-keys/, shown once).
// Needs Postman v11+ (pm.require with npm packages).
const forge = pm.require("npm:node-forge@1.3.1");

if (pm.response.headers.get("X-Response-Encrypted") === "true") {
  const envelope = pm.response.json();
  const keyB64 = pm.environment.get("responseEncryptionKey");
  pm.test("a response key is configured", () => pm.expect(keyB64, "set responseEncryptionKey").to.be.a("string"));

  // Node-forge's API: the IV (the response nonce) is passed to decipher.start below
  // nosemgrep: javascript.node-crypto.security.create-de-cipher-no-iv.create-de-cipher-no-iv
  const decipher = forge.cipher.createDecipher("AES-GCM", forge.util.decode64(keyB64));
  decipher.start({
    iv: forge.util.decode64(envelope.nonce),
    additionalData: envelope.aad,
    tagLength: 128,
    tag: forge.util.createBuffer(forge.util.decode64(envelope.tag)),
  });
  decipher.update(forge.util.createBuffer(forge.util.decode64(envelope.ciphertext)));
  const authentic = decipher.finish();

  pm.test("response decrypts and is authentic (not tampered with)", () => pm.expect(authentic).to.equal(true));
  if (authentic) {
    const body = JSON.parse(forge.util.decodeUtf8(decipher.output.getBytes()));
    pm.environment.set("lastDecryptedResponse", JSON.stringify(body));
    console.log("Decrypted response:", body);
    // Show it in the Visualize tab
    pm.visualizer.set("<pre>{{json}}</pre>", { json: JSON.stringify(body, null, 2) });
  }
}
"""

PRE_REQUEST = """// Ask for encrypted responses when the environment says so
// (security/guides/api-response-encryption.md)
if (pm.environment.get("encryptResponses") === "true") {
  pm.request.headers.upsert({ key: "X-Encrypt-Response", value: "true" });
  const kid = pm.environment.get("responseKeyId");
  if (kid) pm.request.headers.upsert({ key: "X-Encryption-Key-Id", value: kid });
}
// Django form posts (sign-in...) need the CSRF token; harmless elsewhere
const csrf = pm.environment.get("csrfToken");
if (csrf) pm.request.headers.upsert({ key: "X-CSRFToken", value: csrf });"""


def _camel(name):
    head, *rest = name.split("_")
    return head + "".join(part.capitalize() for part in rest)


def _route(pattern):
    """'workspaces/<str:slug>/x/<uuid:pk>/' -> ('workspaces/:slug/x/:pk/', ['slug', 'pk']); regex routes -> None."""
    text = str(pattern)
    if text.startswith("^"):
        return None, []
    names = []

    def replace(match):
        names.append(match.group(2))
        return f":{match.group(2)}"

    return re.sub(r"<(?:(\w+):)?(\w+)>", replace, text), names


def _methods(callback):
    actions = getattr(callback, "actions", None)
    if actions:
        return sorted({method for method in actions if method in METHODS}, key=METHODS.index), actions
    cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
    if cls is None:
        return [], None
    return [method for method in METHODS if hasattr(cls, method)], None


def _doc(callback, method, actions):
    cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
    if cls is None:
        return ""
    target = getattr(cls, actions[method], None) if actions else getattr(cls, method, None)
    doc = inspect.getdoc(target) or inspect.getdoc(cls) or ""
    if doc and inspect.getdoc(target) and inspect.getdoc(cls) and doc == inspect.getdoc(object):
        doc = ""
    return doc.split("\n\n")[0].strip()


def _is_form_view(callback):
    """Plain Django views (sign-in and other redirecting form posts) read request.POST, not JSON."""
    cls = getattr(callback, "view_class", None)
    return cls is not None and not hasattr(callback, "cls")


class Command(BaseCommand):
    help = "Export a Postman collection and environment for the backend API"

    def add_arguments(self, parser):
        parser.add_argument("--out", default="../../docs/api/postman", help="Output directory")

    def handle(self, *args, **options):
        out = Path(options["out"])
        out.mkdir(parents=True, exist_ok=True)
        routes = []
        self._walk(get_resolver().url_patterns, "", routes)

        folders = {area[1]: {} for area in AREAS}
        seen = set()
        variables_used = set()
        for path, names, callback in routes:
            area = next((area for area in AREAS if path.startswith(area[0])), None)
            if area is None:
                continue
            methods, actions = _methods(callback)
            group = self._group(path, area[0])
            for method in methods:
                key = (method, path)
                if key in seen:
                    continue
                seen.add(key)
                for name in names:
                    variables_used.add(VARIABLES.get(name, _camel(name)))
                folders[area[1]].setdefault(group, []).append(
                    self._request(method, path, names, callback, actions, area)
                )

        items = [self._getting_started()]
        for prefix, name, description, auth in AREAS:
            groups = folders[name]
            if not groups:
                continue
            folder = {
                "name": name,
                "description": description,
                "item": [
                    {"name": group, "item": sorted(requests, key=lambda item: item["name"])}
                    for group, requests in sorted(groups.items())
                ],
            }
            folder["auth"] = (
                {
                    "type": "apikey",
                    "apikey": [
                        {"key": "key", "value": "X-Api-Key", "type": "string"},
                        {"key": "value", "value": "{{apiKey}}", "type": "string"},
                        {"key": "in", "value": "header", "type": "string"},
                    ],
                }
                if auth == "apikey"
                else {"type": "noauth"}
            )
            items.append(folder)

        decrypt = POSTMAN_DECRYPT_SCRIPT
        collection = {
            "info": {
                "_postman_id": COLLECTION_ID,
                "name": "Eaglelion API",
                "description": (
                    "Every backend endpoint, generated from the URL configuration "
                    "(`python manage.py export_postman_collection`).\n\n"
                    "1. Import this collection and the Eaglelion-Local environment; set `email`/`password` "
                    "(or `apiKey` for the v1 API).\n2. Run **Getting started** in order.\n3. Fill path variables "
                    "(`workspaceSlug`, `projectId`, ...) in the environment.\n\nEncrypted responses: create a key "
                    "(Getting started > Create a response encryption key), then set `encryptResponses` to `true`; "
                    "the collection's post-response script decrypts and shows them in Visualize."
                ),
                "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            },
            "item": items,
            "event": [
                {"listen": "prerequest", "script": {"type": "text/javascript", "exec": PRE_REQUEST.split("\n")}},
                {"listen": "test", "script": {"type": "text/javascript", "exec": decrypt.split("\n")}},
            ],
            "variable": [{"key": "baseUrl", "value": "http://localhost:8000"}],
        }
        environment = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "eaglelion-local-environment")),
            "name": "Eaglelion Local",
            "values": [
                {"key": "baseUrl", "value": "http://localhost:8000", "type": "default", "enabled": True},
                {"key": "email", "value": "", "type": "default", "enabled": True},
                {"key": "password", "value": "", "type": "secret", "enabled": True},
                {"key": "twoFactorCode", "value": "", "type": "default", "enabled": True},
                {"key": "apiKey", "value": "", "type": "secret", "enabled": True},
                {"key": "csrfToken", "value": "", "type": "default", "enabled": True},
                {"key": "encryptResponses", "value": "false", "type": "default", "enabled": True},
                {"key": "responseEncryptionKey", "value": "", "type": "secret", "enabled": True},
                {"key": "responseKeyId", "value": "", "type": "default", "enabled": True},
            ]
            + [
                {"key": name, "value": "", "type": "default", "enabled": True}
                for name in sorted(variables_used)
                if name not in {"responseKeyId"}
            ],
            "_postman_variable_scope": "environment",
        }
        collection_path = out / "Eaglelion-API.postman_collection.json"
        environment_path = out / "Eaglelion-Local.postman_environment.json"
        collection_path.write_text(json.dumps(collection, indent=2) + "\n")
        environment_path.write_text(json.dumps(environment, indent=2) + "\n")
        count = sum(len(requests) for groups in folders.values() for requests in groups.values())
        self.stdout.write(self.style.SUCCESS(f"{count} requests -> {collection_path}, {environment_path}"))

    def _walk(self, patterns, prefix, routes):
        for pattern in patterns:
            route, names = _route(pattern.pattern)
            if route is None:
                continue
            if isinstance(pattern, URLResolver):
                self._walk(pattern.url_patterns, prefix + route, routes)
            elif isinstance(pattern, URLPattern):
                routes.append((prefix + route, names_of(prefix + route), pattern.callback))

    def _group(self, path, prefix):
        parts = [part for part in path[len(prefix) :].split("/") if part and not part.startswith(":")]
        if parts[:1] == ["workspaces"] and len(parts) > 1:
            parts = parts[1:]
            if parts[:1] == ["projects"] and len(parts) > 1:
                parts = parts[1:]
        if parts[:1] == ["users"] and len(parts) > 1 and parts[1] == "me":
            parts = parts[2:] or ["me"]
        return (parts[0] if parts else "root").replace("-", " ")

    def _request(self, method, path, names, callback, actions, area):
        url_path = [part for part in path.split("/") if part != ""]
        request = {
            "method": method.upper(),
            "header": [{"key": "Accept", "value": "application/json"}],
            "url": {
                "raw": "{{baseUrl}}/" + path,
                "host": ["{{baseUrl}}"],
                "path": url_path + ([""] if path.endswith("/") else []),
                "variable": [{"key": name, "value": "{{" + VARIABLES.get(name, _camel(name)) + "}}"} for name in names],
            },
            "description": _doc(callback, method, actions),
        }
        if method in ("post", "put", "patch"):
            if _is_form_view(callback):
                request["body"] = {
                    "mode": "urlencoded",
                    "urlencoded": [
                        {"key": "csrfmiddlewaretoken", "value": "{{csrfToken}}"},
                    ],
                }
            else:
                request["header"].append({"key": "Content-Type", "value": "application/json"})
                request["body"] = {"mode": "raw", "raw": "{}", "options": {"raw": {"language": "json"}}}
        return {"name": f"{method.upper()} /{path}", "request": request}

    def _getting_started(self):
        def item(name, method, path, description, body=None, tests=None, form=None):
            request = {
                "method": method,
                "header": [{"key": "Accept", "value": "application/json"}],
                "url": {
                    "raw": "{{baseUrl}}/" + path,
                    "host": ["{{baseUrl}}"],
                    "path": [part for part in path.split("/") if part] + [""],
                },
                "description": description,
            }
            if body is not None:
                request["header"].append({"key": "Content-Type", "value": "application/json"})
                request["body"] = {
                    "mode": "raw",
                    "raw": json.dumps(body, indent=2),
                    "options": {"raw": {"language": "json"}},
                }
            if form is not None:
                request["body"] = {"mode": "urlencoded", "urlencoded": [{"key": k, "value": v} for k, v in form]}
            entry = {"name": name, "request": request}
            if tests:
                entry["event"] = [{"listen": "test", "script": {"type": "text/javascript", "exec": tests}}]
            return entry

        return {
            "name": "Getting started",
            "description": "Run these in order to get a signed-in session (cookies are kept by Postman).",
            "item": [
                item(
                    "1. Get a CSRF token",
                    "GET",
                    "auth/get-csrf-token/",
                    "Needed by the form-based sign-in.",
                    tests=['pm.environment.set("csrfToken", pm.response.json().csrf_token);'],
                ),
                item(
                    "2. Sign in with email and password",
                    "POST",
                    "auth/sign-in/",
                    "Redirects (302) back to the app; the session cookie is set. Check the Location header for an "
                    "error_code if it didn't work. Limited to 10 attempts a minute and locked after repeated wrong "
                    "passwords.",
                    form=[
                        ("csrfmiddlewaretoken", "{{csrfToken}}"),
                        ("email", "{{email}}"),
                        ("password", "{{password}}"),
                    ],
                ),
                item(
                    "3. Two-factor status",
                    "GET",
                    "api/users/me/two-factor/",
                    "required/verified: if required and not verified, run step 4.",
                ),
                item(
                    "4. Confirm with a two-factor code",
                    "POST",
                    "api/users/me/two-factor/verify/",
                    "The 6-digit code from the authenticator app (only when an admin requires two-factor for you).",
                    body={"code": "{{twoFactorCode}}"},
                ),
                item("5. Who am I", "GET", "api/users/me/", "The signed-in user."),
                item(
                    "6. Create a response encryption key",
                    "POST",
                    "api/users/me/response-encryption-keys/",
                    "Shown once: stored in responseEncryptionKey / responseKeyId. Then set encryptResponses=true.",
                    body={"label": "postman"},
                    tests=[
                        "const data = pm.response.json();",
                        'if (data.key) { pm.environment.set("responseEncryptionKey", data.key); '
                        'pm.environment.set("responseKeyId", data.key_id); }',
                    ],
                ),
                item(
                    "7. Sign out",
                    "POST",
                    "auth/sign-out/",
                    "Ends the session.",
                    form=[("csrfmiddlewaretoken", "{{csrfToken}}")],
                ),
            ],
        }


def names_of(path):
    return re.findall(r":(\w+)", path)
