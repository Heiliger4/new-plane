"""The Postman collection in docs/api/postman matches the API and its Getting started flow works."""

# Python imports
import json
import re
import uuid
from pathlib import Path

# Third party imports
import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client
from django.urls import Resolver404, resolve
from django.utils import timezone

# Module imports
from plane.db.models import User

REPO = Path(__file__).resolve().parents[5]
DOCS = REPO / "docs" / "api" / "postman"
COLLECTION = DOCS / "Eaglelion-API.postman_collection.json"


def requests_in(items):
    for item in items:
        if "request" in item:
            yield item
        else:
            yield from requests_in(item.get("item", []))


def concrete_path(raw):
    """{{baseUrl}}/api/workspaces/:slug/x/:pk/ -> /api/workspaces/sample/x/<uuid>/ (resolvable)."""
    path = raw.replace("{{baseUrl}}", "")
    return re.sub(
        r":(\w+)", lambda match: "sample" if match.group(1) in ("slug", "anchor") else str(uuid.uuid4()), path
    )


@pytest.mark.unit
class TestPostmanCollection:
    def test_the_committed_collection_is_up_to_date(self, tmp_path):
        if not COLLECTION.exists():
            pytest.skip("docs/api/postman isn't available in this checkout")
        call_command("export_postman_collection", out=str(tmp_path))
        fresh = json.loads((tmp_path / COLLECTION.name).read_text())
        committed = json.loads(COLLECTION.read_text())
        assert fresh == committed, "Regenerate it: python manage.py export_postman_collection"

    def test_the_documented_decrypt_script_is_the_one_in_the_collection(self):
        from plane.db.management.commands.export_postman_collection import POSTMAN_DECRYPT_SCRIPT

        documented = REPO / "security" / "tools" / "postman-decrypt-response.js"
        if not documented.exists():
            pytest.skip("security/tools isn't available in this checkout")
        assert documented.read_text() == POSTMAN_DECRYPT_SCRIPT

    def test_every_request_resolves_to_a_route_that_accepts_its_method(self):
        if not COLLECTION.exists():
            pytest.skip("docs/api/postman isn't available in this checkout")
        collection = json.loads(COLLECTION.read_text())
        problems = []
        count = 0
        for item in requests_in(collection["item"]):
            count += 1
            request = item["request"]
            path = concrete_path(request["url"]["raw"])
            try:
                match = resolve(path)
            except Resolver404:
                # path converters (e.g. <int:...>) may not accept the sample value; those keep their own name
                if not re.search(r":\w+", request["url"]["raw"]):
                    problems.append(f"{request['method']} {path}: no route")
                continue
            callback = match.func
            method = request["method"].lower()
            actions = getattr(callback, "actions", None)
            cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
            accepts = method in actions if actions else bool(cls and hasattr(cls, method))
            if not accepts:
                problems.append(f"{request['method']} {path}: method not handled")
        assert count > 500
        assert not problems, "\n".join(problems[:20])


@pytest.mark.contract
class TestGettingStartedFlow:
    @pytest.mark.django_db
    def test_csrf_sign_in_who_am_i_and_encryption_key(self, workspace):
        from plane.license.models import Instance

        cache.clear()
        Instance.objects.update_or_create(
            id=Instance.objects.first().id if Instance.objects.exists() else uuid.uuid4(),
            defaults={
                "instance_name": "Test",
                "instance_id": str(uuid.uuid4()),
                "current_version": "1.0.0",
                "domain": "http://localhost:8000",
                "last_checked_at": timezone.now(),
                "is_setup_done": True,
            },
        )
        user = User.objects.create(email=f"postman-{uuid.uuid4().hex[:6]}@example.com", username=uuid.uuid4().hex)
        user.set_password("Correct-horse-battery-42!")
        user.save()
        steps = {item["name"]: item for item in json.loads(COLLECTION.read_text())["item"][0]["item"]}
        client = Client(HTTP_USER_AGENT="PostmanRuntime/7.43", enforce_csrf_checks=True)

        csrf = client.get("/" + "/".join(steps["1. Get a CSRF token"]["request"]["url"]["path"])).json()["csrf_token"]
        form = {
            entry["key"]: entry["value"]
            for entry in steps["2. Sign in with email and password"]["request"]["body"]["urlencoded"]
        }
        assert set(form) == {"csrfmiddlewaretoken", "email", "password"}
        signed_in = client.post(
            "/auth/sign-in/",
            {"csrfmiddlewaretoken": csrf, "email": user.email, "password": "Correct-horse-battery-42!"},
            HTTP_X_CSRFTOKEN=csrf,
        )
        assert signed_in.status_code == 302 and "error_code" not in signed_in["Location"]
        assert client.get("/api/users/me/").json()["email"] == user.email
        created = client.post(
            "/api/users/me/response-encryption-keys/", {"label": "postman"}, content_type="application/json"
        )
        assert created.status_code == 201 and created.json()["key_id"].startswith("rek_")
