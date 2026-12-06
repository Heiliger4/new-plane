"""
Security regression tests: encrypted API responses, data encryption at rest, brute-force and rate-limit protection,
cross-site request protection, security headers, and the access-control fixes from the security audit.
"""

# Python imports
import base64
import json
import uuid
from unittest import mock

# Third party imports
import pytest
from cryptography.exceptions import InvalidTag
from django.core.cache import cache
from django.db import connection
from django.test import Client, override_settings
from rest_framework.test import APIClient

# Module imports
from plane.authentication import login_guard
from plane.db.models import (
    APIToken,
    DeployBoard,
    FileAsset,
    IssueView,
    Page,
    PageShareMember,
    Project,
    ProjectMember,
    ProjectPage,
    ResponseEncryptionKey,
    User,
    Webhook,
    Workspace,
    WorkspaceMember,
)
from plane.middleware.response_encryption import CONTENT_TYPE, decrypt_payload
from plane.utils import crypto, totp
from plane.utils.ceo_assistant.readonly import QueryRefused, check_query

PASSWORD = "Correct-horse-battery-42!"
KEYS_URL = "/api/users/me/response-encryption-keys/"
ME_URL = "/api/users/me/"


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


def make_user(prefix="u", password=PASSWORD):
    uid = uuid.uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}", first_name=prefix)
    user.set_password(password)
    user.save()
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def session_client(user):
    client = APIClient()
    client.force_login(user)
    return client


def new_key(client, label="postman"):
    response = client.post(KEYS_URL, {"label": label}, format="json")
    assert response.status_code == 201, response.content
    return response.json()


def open_envelope(response, key_b64):
    assert response["X-Response-Encrypted"] == "true"
    assert response["Content-Type"].startswith(CONTENT_TYPE)
    envelope = response.json()
    assert envelope["encrypted"] is True and envelope["alg"] == "AES-256-GCM"
    return envelope, json.loads(decrypt_payload(base64.b64decode(key_b64), envelope))


# ---------------------------------------------------------------------------------------------- response encryption


@pytest.mark.contract
class TestResponseEncryption:
    @pytest.mark.django_db
    def test_key_is_shown_once_and_stored_encrypted(self, create_user):
        client = client_for(create_user)
        created = new_key(client)
        assert created["key_id"].startswith("rek_") and len(base64.b64decode(created["key"])) == 32
        listed = client.get(KEYS_URL).json()
        assert listed[0]["key_id"] == created["key_id"] and "key" not in listed[0]
        with connection.cursor() as cursor:
            cursor.execute("SELECT key FROM response_encryption_keys WHERE key_id = %s", [created["key_id"]])
            stored = cursor.fetchone()[0]
        assert stored.startswith("enc:v1:") and created["key"] not in stored

    @pytest.mark.django_db
    def test_without_the_header_or_with_false_responses_are_unchanged(self, create_user):
        client = session_client(create_user)
        plain = client.get(ME_URL)
        assert plain.status_code == 200 and plain.json()["email"] == create_user.email
        assert "X-Response-Encrypted" not in plain
        off = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="false")
        assert off.json()["email"] == create_user.email and off["X-Response-Encrypted"] == "false"

    @pytest.mark.django_db
    def test_encrypted_response_decrypts_to_the_same_json_with_the_same_status(self, create_user):
        client = session_client(create_user)
        key = new_key(client)
        response = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true")
        assert response.status_code == 200
        assert response["Cache-Control"] == "no-store" and "X-Encrypt-Response" in response["Vary"]
        envelope, body = open_envelope(response, key["key"])
        assert envelope["kid"] == key["key_id"] and body["email"] == create_user.email
        assert len(base64.b64decode(envelope["nonce"])) == 12 and len(base64.b64decode(envelope["tag"])) == 16
        # a fresh nonce every time
        again = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true").json()
        assert again["nonce"] != envelope["nonce"] and again["ciphertext"] != envelope["ciphertext"]
        assert ResponseEncryptionKey.objects.get(key_id=key["key_id"]).last_used_at is not None

    @pytest.mark.django_db
    def test_error_responses_are_encrypted_too_and_keep_their_status(self, create_user):
        client = session_client(create_user)
        key = new_key(client)
        response = client.get("/api/workspaces/no-such-workspace/projects/", HTTP_X_ENCRYPT_RESPONSE="true")
        assert response.status_code in (403, 404)
        envelope, body = open_envelope(response, key["key"])
        assert envelope["aad"].endswith(f"|{response.status_code}") and "error" in json.dumps(body).lower()

    @pytest.mark.django_db
    def test_malformed_header_is_rejected_before_anything_happens(self, create_user):
        client = session_client(create_user)
        new_key(client)
        for value in ("yes", "1", "TRUE please", ""):
            response = client.post(
                "/api/users/api-tokens/", {"label": "x"}, format="json", HTTP_X_ENCRYPT_RESPONSE=value
            )
            assert response.status_code == 400
            assert response.json()["code"] == "INVALID_ENCRYPT_RESPONSE_HEADER"
        # the request never reached the view
        assert not APIToken.objects.filter(user=create_user).exists()

    @pytest.mark.django_db
    def test_header_never_bypasses_authentication_or_authorization(self, create_user, workspace):
        anonymous = APIClient().get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true")
        assert anonymous.status_code == 401
        assert anonymous.json()["code"] == "ENCRYPTION_REQUIRES_AUTHENTICATION"
        # someone outside the workspace still gets a refusal (encrypted), never the data
        outsider = make_user("outsider")
        client = session_client(outsider)
        key = new_key(client)
        response = client.get(f"/api/workspaces/{workspace.slug}/projects/", HTTP_X_ENCRYPT_RESPONSE="true")
        assert response.status_code == 403
        _, body = open_envelope(response, key["key"])
        assert "id" not in body

    @pytest.mark.django_db
    def test_no_key_unknown_key_or_someone_elses_key_is_refused(self, create_user):
        client = session_client(create_user)
        missing = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true")
        assert missing.status_code == 400 and missing.json()["code"] == "ENCRYPTION_KEY_NOT_PROVISIONED"
        new_key(client)
        bad_id = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true", HTTP_X_ENCRYPTION_KEY_ID="nope")
        assert bad_id.json()["code"] == "INVALID_ENCRYPTION_KEY_ID"
        other_key = new_key(session_client(make_user("other")))
        stolen = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true", HTTP_X_ENCRYPTION_KEY_ID=other_key["key_id"])
        assert stolen.status_code == 400 and stolen.json()["code"] == "ENCRYPTION_KEY_UNAVAILABLE"

    @pytest.mark.django_db
    def test_tampering_and_wrong_keys_are_detected(self, create_user):
        client = session_client(create_user)
        key = new_key(client)
        envelope = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true").json()
        raw_key = base64.b64decode(key["key"])

        def flipped(value):
            data = bytearray(base64.b64decode(value))
            data[0] ^= 1
            return base64.b64encode(bytes(data)).decode()

        for change in (
            {"ciphertext": flipped(envelope["ciphertext"])},
            {"tag": flipped(envelope["tag"])},
            {"nonce": flipped(envelope["nonce"])},
            {"aad": envelope["aad"].replace("|200", "|500")},
        ):
            with pytest.raises(InvalidTag):
                decrypt_payload(raw_key, {**envelope, **change})
        with pytest.raises(InvalidTag):
            decrypt_payload(b"\x00" * 32, envelope)

    @pytest.mark.django_db
    def test_key_rotation_and_revocation(self, create_user):
        client = session_client(create_user)
        first = new_key(client, "first")
        second = new_key(client, "second")
        # the newest key is used by default; an older one can still be chosen
        assert client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true").json()["kid"] == second["key_id"]
        chosen = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true", HTTP_X_ENCRYPTION_KEY_ID=first["key_id"])
        open_envelope(chosen, first["key"])
        assert client.delete(f"{KEYS_URL}{first['key_id']}/").status_code == 204
        revoked = client.get(ME_URL, HTTP_X_ENCRYPT_RESPONSE="true", HTTP_X_ENCRYPTION_KEY_ID=first["key_id"])
        assert revoked.status_code == 400 and revoked.json()["code"] == "ENCRYPTION_KEY_UNAVAILABLE"
        # nobody can revoke someone else's key
        other = session_client(make_user("other"))
        assert other.delete(f"{KEYS_URL}{second['key_id']}/").status_code == 404

    @pytest.mark.django_db
    def test_api_key_clients_can_provision_and_use_encryption(self, create_user):
        token = APIToken.objects.create(user=create_user, label="postman")
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=token.plain_token)
        key = new_key(client)
        response = client.get("/api/v1/users/me/", HTTP_X_ENCRYPT_RESPONSE="true")
        assert response.status_code == 200
        _, body = open_envelope(response, key["key"])
        assert body["email"] == create_user.email

    @pytest.mark.django_db
    def test_responses_that_are_not_json_are_left_alone(self, create_user):
        client = session_client(create_user)
        key = new_key(client)
        revoke = client.delete(f"{KEYS_URL}{key['key_id']}/")  # key endpoints are excluded and stay readable
        assert revoke.status_code == 204
        key = new_key(client)
        token = client.post("/api/users/api-tokens/", {"label": "x"}, format="json").json()
        deleted = client.delete(f"/api/users/api-tokens/{token['id']}/", HTTP_X_ENCRYPT_RESPONSE="true")
        assert deleted.status_code == 204 and deleted["X-Response-Encrypted"] == "false"


# ---------------------------------------------------------------------------------------------- encryption at rest


@pytest.mark.unit
class TestDataEncryption:
    def test_seal_round_trip_tamper_context_and_unknown_key(self, settings):
        sealed = crypto.seal("hello", "ctx")
        assert sealed.startswith("enc:v1:") and crypto.unseal_text(sealed, "ctx") == "hello"
        assert crypto.seal("hello", "ctx") != sealed
        with pytest.raises(crypto.DecryptionError):
            crypto.unseal(sealed, "other-context")
        body = sealed.rsplit(":", 1)
        tampered = body[0] + ":" + ("A" if body[1][5] != "A" else "B").join([body[1][:5], body[1][6:]])
        with pytest.raises(crypto.DecryptionError):
            crypto.unseal(tampered, "ctx")
        with pytest.raises(crypto.DecryptionError):
            crypto.unseal(sealed.replace(f":{crypto.current_key_id()}:", ":nokey:"), "ctx")

    def test_key_ring_rotation_keeps_old_values_readable(self, monkeypatch):
        old = base64.b64encode(b"\x01" * 32).decode()
        new = base64.b64encode(b"\x02" * 32).decode()
        monkeypatch.setenv("DATA_ENCRYPTION_KEYS", f"k1:{old}")
        sealed_old = crypto.seal("secret", "ctx")
        monkeypatch.setenv("DATA_ENCRYPTION_KEYS", f"k2:{new},k1:{old}")
        assert crypto.current_key_id() == "k2" and crypto.needs_rotation(sealed_old)
        assert crypto.unseal_text(sealed_old, "ctx") == "secret"
        monkeypatch.setenv("DATA_ENCRYPTION_KEYS", "k1:not-base64!")
        with pytest.raises(crypto.EncryptionConfigError):
            crypto.keyring()

    def test_totp_refuses_an_empty_or_unreadable_secret(self):
        # with an empty key the "right" code is computable by anyone; it must never be accepted
        code = totp.code_at("", totp.current_step())
        assert totp.matching_step("", code) is None
        assert totp.matching_step(None, code) is None
        secret = totp.new_secret()
        assert totp.matching_step(secret, totp.code_at(secret, totp.current_step())) is not None

    @pytest.mark.django_db
    def test_api_tokens_are_stored_hashed_and_still_work(self, create_user):
        token = APIToken.objects.create(user=create_user, label="ci")
        assert token.plain_token.startswith("plane_api_") and token.token.startswith("sha256:")
        assert not APIToken.objects.filter(token=token.plain_token).exists()
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=token.plain_token)
        assert client.get("/api/v1/users/me/").status_code == 200
        client.credentials(HTTP_X_API_KEY=token.token)  # the stored hash is not a usable token
        assert client.get("/api/v1/users/me/").status_code in (401, 403)
        created = client_for(create_user).post("/api/users/api-tokens/", {"label": "new"}, format="json").json()
        assert created["token"].startswith("plane_api_")

    @pytest.mark.django_db
    def test_webhook_secrets_are_encrypted_in_the_database(self, workspace):
        webhook = Webhook.objects.create(workspace=workspace, url="https://example.com/hook")
        secret = Webhook.objects.get(pk=webhook.pk).secret_key
        with connection.cursor() as cursor:
            cursor.execute("SELECT secret_key FROM webhooks WHERE id = %s", [webhook.pk])
            stored = cursor.fetchone()[0]
        assert stored.startswith("enc:v1:") and secret not in stored and len(secret) > 10


# ------------------------------------------------------------------------------------------- brute force & rate limits


@pytest.fixture
def instance(db):
    from django.utils import timezone

    from plane.license.models import Instance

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


@pytest.mark.contract
class TestBruteForce:
    @pytest.mark.django_db
    def test_repeated_wrong_passwords_lock_the_account_even_for_the_right_one(self, instance):
        user = make_user("victim")
        for _ in range(login_guard.MAX_FAILURES):
            login_guard.record_failure(user.email)
        browser = Client(HTTP_USER_AGENT="Mozilla/5.0")
        response = browser.post("/auth/sign-in/", {"email": user.email, "password": PASSWORD})
        assert "RATE_LIMIT_EXCEEDED" in response["Location"]
        assert "_auth_user_id" not in browser.session
        login_guard.reset(user.email)
        response = browser.post("/auth/sign-in/", {"email": user.email, "password": PASSWORD})
        assert "error_code" not in response["Location"]

    @pytest.mark.django_db
    def test_wrong_passwords_count_towards_the_lock(self, instance):
        user = make_user("victim")
        browser = Client(HTTP_USER_AGENT="Mozilla/5.0")
        with mock.patch("plane.authentication.views.app.email.authentication_throttle_allows", return_value=True):
            for _ in range(login_guard.MAX_FAILURES):
                browser.post("/auth/sign-in/", {"email": user.email, "password": "wrong"})
        assert login_guard.is_locked(user.email)

    @pytest.mark.django_db
    def test_password_sign_in_is_throttled_per_client(self, instance):
        browser = Client(HTTP_USER_AGENT="Mozilla/5.0")
        locations = [
            browser.post("/auth/sign-in/", {"email": f"a{i}@example.com", "password": "x"})["Location"]
            for i in range(12)
        ]
        assert any("RATE_LIMIT_EXCEEDED" in location for location in locations)

    @pytest.mark.django_db
    def test_a_forged_x_forwarded_for_doesnt_escape_the_throttle(self, instance, settings):
        rest = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        with override_settings(REST_FRAMEWORK=rest, TRUSTED_PROXY_COUNT=1):
            browser = Client(HTTP_USER_AGENT="Mozilla/5.0")
            locations = [
                browser.post(
                    "/auth/sign-in/",
                    {"email": f"a{i}@example.com", "password": "x"},
                    # the client writes a new address each time; the proxy appends the one it really saw
                    HTTP_X_FORWARDED_FOR=f"203.0.113.{i}, 198.51.100.7",
                )["Location"]
                for i in range(12)
            ]
        assert any("RATE_LIMIT_EXCEEDED" in location for location in locations)

    def test_client_ip_is_the_one_the_trusted_proxy_saw(self, settings):
        from django.test import RequestFactory

        from plane.utils.ip_address import get_client_ip

        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 198.51.100.7", REMOTE_ADDR="10.0.0.2")
        settings.TRUSTED_PROXY_COUNT = 1
        assert get_client_ip(request) == "198.51.100.7"
        settings.TRUSTED_PROXY_COUNT = 0
        assert get_client_ip(request) == "10.0.0.2"


# ---------------------------------------------------------------------------------------------- CSRF, CORS, headers


@pytest.mark.contract
class TestBrowserProtections:
    @pytest.mark.django_db
    def test_cookie_writes_from_another_site_are_refused(self, create_user, settings):
        client = session_client(create_user)
        evil = client.post("/api/users/api-tokens/", {"label": "x"}, format="json", HTTP_ORIGIN="https://evil.example")
        assert evil.status_code == 403 and evil.json()["code"] == "CSRF_ORIGIN_MISMATCH"
        nulled = client.post("/api/users/api-tokens/", {"label": "x"}, format="json", HTTP_ORIGIN="null")
        assert nulled.status_code == 403
        via_referer = client.post(
            "/api/users/api-tokens/", {"label": "x"}, format="json", HTTP_REFERER="https://evil.example/page"
        )
        assert via_referer.status_code == 403
        assert not APIToken.objects.filter(user=create_user).exists()
        trusted = settings.CSRF_TRUSTED_ORIGINS[0] if settings.CSRF_TRUSTED_ORIGINS else "http://testserver"
        ok = client.post("/api/users/api-tokens/", {"label": "x"}, format="json", HTTP_ORIGIN=trusted)
        assert ok.status_code == 201
        # reads and cookie-less clients (API keys, Postman) aren't affected
        assert client.get(ME_URL, HTTP_ORIGIN="https://evil.example").status_code == 200
        token = APIToken.objects.create(user=create_user, label="k")
        api = APIClient()
        api.credentials(HTTP_X_API_KEY=token.plain_token)
        assert api.get("/api/v1/users/me/", HTTP_ORIGIN="https://evil.example").status_code == 200

    @pytest.mark.django_db
    def test_credentialed_cors_is_never_open_to_any_site(self, create_user, settings):
        assert not getattr(settings, "CORS_ALLOW_ALL_ORIGINS", False)
        response = session_client(create_user).get(ME_URL, HTTP_ORIGIN="https://evil.example")
        assert response.get("Access-Control-Allow-Origin") != "https://evil.example"

    @pytest.mark.django_db
    def test_api_responses_carry_security_headers(self, create_user):
        response = session_client(create_user).get(ME_URL)
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["X-Frame-Options"] == "DENY"
        assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "default-src 'none'" in response["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
        assert "camera=()" in response["Permissions-Policy"]
        assert "Server" not in response


# ---------------------------------------------------------------------------------------------- access control fixes


@pytest.fixture
def published(workspace, create_user):
    project = Project.objects.create(name="Public", identifier="PUB", workspace=workspace)
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20)
    board = DeployBoard.objects.create(
        workspace=workspace, project=project, entity_name="project", entity_identifier=project.id
    )
    asset = FileAsset.objects.create(
        workspace=workspace, project=project, asset="x/y.png", attributes={"name": "y.png"}, is_uploaded=True
    )
    FileAsset.objects.filter(pk=asset.pk).update(created_by=create_user)
    return {"project": project, "board": board, "asset": asset}


@pytest.mark.contract
class TestAccessControlFixes:
    @pytest.mark.django_db
    def test_visitors_cannot_delete_or_change_files_they_didnt_upload(self, published):
        url = f"/api/public/assets/v2/anchor/{published['board'].anchor}/{published['asset'].pk}/"
        assert client_for(make_user("outsider")).delete(url).status_code == 403  # not invited to the project
        # an invited guest still can't touch a file someone else uploaded
        visitor = make_user("visitor")
        ProjectMember.objects.create(project=published["project"], member=visitor, role=5, is_active=True)
        stranger = client_for(visitor)
        assert stranger.delete(url).status_code == 404
        assert stranger.patch(url, {"attributes": {"name": "pwned"}}, format="json").status_code == 404
        restore = f"/api/public/assets/v2/anchor/{published['board'].anchor}/restore/{published['asset'].pk}/"
        assert stranger.post(restore).status_code == 404
        asset = FileAsset.all_objects.get(pk=published["asset"].pk)
        assert asset.is_deleted is False and asset.attributes["name"] == "y.png"

    @pytest.mark.django_db
    def test_api_attachment_list_needs_project_membership(self, published, workspace):
        outsider = make_user("outsider")
        WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15)
        token = APIToken.objects.create(user=outsider, label="k")
        api = APIClient()
        api.credentials(HTTP_X_API_KEY=token.plain_token)
        url = (
            f"/api/v1/workspaces/{workspace.slug}/projects/{published['project'].id}"
            f"/issues/{uuid.uuid4()}/issue-attachments/"
        )
        assert api.get(url).status_code == 403

    @pytest.mark.django_db
    def test_saved_views_of_another_workspace_cannot_be_read(self, workspace, create_user):
        view = IssueView.objects.create(workspace=workspace, name="Board", access=1, owned_by=create_user)
        other_workspace_admin = make_user("other")
        Workspace.objects.create(name="Other", slug=f"other-{uuid.uuid4().hex[:6]}", owner=other_workspace_admin)
        response = client_for(other_workspace_admin).get(f"/api/workspaces/{workspace.slug}/views/{view.pk}/")
        assert response.status_code == 403

    @pytest.mark.django_db
    def test_search_doesnt_reveal_private_page_titles(self, workspace, create_user):
        project = Project.objects.create(name="Docs", identifier="DOCS", workspace=workspace)
        teammate = make_user("teammate")
        WorkspaceMember.objects.create(workspace=workspace, member=teammate, role=15)
        for member, role in ((create_user, 20), (teammate, 15)):
            ProjectMember.objects.create(workspace=workspace, project=project, member=member, role=role)
        private = Page.objects.create(
            workspace=workspace, owned_by=create_user, access=Page.PRIVATE_ACCESS, name="Layoffs plan"
        )
        public = Page.objects.create(
            workspace=workspace, owned_by=create_user, access=Page.PUBLIC_ACCESS, name="Layoffs FAQ"
        )
        for page in (private, public):
            ProjectPage.objects.create(workspace=workspace, project=project, page=page)

        def titles(user):
            data = (
                client_for(user)
                .get(f"/api/workspaces/{workspace.slug}/search/", {"search": "Layoffs", "entities": "page"})
                .json()
            )
            return {page["name"] for page in data["results"]["page"]}

        assert titles(teammate) == {"Layoffs FAQ"}
        assert titles(create_user) == {"Layoffs plan", "Layoffs FAQ"}
        PageShareMember.objects.create(workspace=workspace, page=private, user=teammate)
        assert titles(teammate) == {"Layoffs plan", "Layoffs FAQ"}


# ---------------------------------------------------------------------------------------------- assistant SQL


@pytest.mark.unit
class TestAssistantQueryChecks:
    @pytest.mark.parametrize(
        "sql",
        [
            "SELECT u.display_name, u.email FROM users u",
            "SELECT * FROM users",
            "WITH x AS (SELECT id FROM issues) SELECT count(*) FROM x",
            "SELECT i.name FROM issues i LEFT JOIN states s ON s.id = i.state_id ORDER BY i.created_at DESC LIMIT 5",
        ],
    )
    def test_ordinary_reads_are_allowed(self, sql):
        check_query(sql)

    @pytest.mark.parametrize(
        "sql",
        [
            "SELECT row_to_json(u) FROM users u",
            "SELECT u FROM users u",
            "SELECT users FROM users",
            "SELECT (u).* FROM users u",
            "WITH x AS (SELECT * FROM users) SELECT x FROM x",
            "SELECT query_to_xml('select * from api_tokens', true, true, '')",
            "SELECT * FROM ts_stat('select password from users')",
            "SELECT t.id FROM user_two_factors t",
            "SELECT to_jsonb(t) FROM webhooks t",
            "SELECT k.key_id FROM response_encryption_keys k",
        ],
    )
    def test_ways_round_the_secret_filters_are_refused(self, sql):
        with pytest.raises(QueryRefused):
            check_query(sql)
