"""Security alerts: account lockouts and Super Admin sign-ins are logged and emailed to the instance admins."""

# Python imports
import uuid
from unittest import mock

# Third party imports
import pytest
from django.core import mail
from django.core.cache import cache
from django.core.mail import get_connection
from django.test import Client
from django.utils import timezone

# Module imports
from plane.authentication import login_guard
from plane.bgtasks.security_alert_task import security_alert_email
from plane.db.models import User
from plane.license.models import Instance, InstanceAdmin
from plane.utils import security_alerts

PASSWORD = "Correct-horse-battery-42!"


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def instance(db):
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
    return Instance.objects.first()


def make_user(prefix="u"):
    uid = uuid.uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}")
    user.set_password(PASSWORD)
    user.save()
    return user


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0 (X11; Linux x86_64) Chrome/130")


@pytest.mark.contract
class TestSecurityAlerts:
    @pytest.mark.django_db
    def test_locking_an_account_raises_one_alert(self, instance):
        user = make_user("victim")
        client = browser()
        with (
            mock.patch("plane.authentication.views.app.email.authentication_throttle_allows", return_value=True),
            mock.patch.object(security_alert_email, "delay") as email,
            mock.patch.object(security_alerts.logger, "warning") as log,
        ):
            for _ in range(login_guard.MAX_FAILURES + 3):
                client.post("/auth/sign-in/", {"email": user.email, "password": "wrong"})
        assert login_guard.is_locked(user.email)
        email.assert_called_once()
        event, account, ip, _agent, details = email.call_args.args
        assert (event, account) == ("account-locked", user.email)
        assert ip and details["failures"] == login_guard.MAX_FAILURES
        logged = [call.kwargs["extra"] for call in log.call_args_list]
        assert [entry["security_event"] for entry in logged] == ["account-locked"]
        assert "wrong" not in str(logged)  # the password typed is never logged

    @pytest.mark.django_db
    def test_god_mode_sign_in_raises_an_alert(self, instance):
        admin = make_user("admin")
        InstanceAdmin.objects.create(user=admin, role=20, instance=instance)
        with mock.patch.object(security_alert_email, "delay") as email:
            response = browser().post("/api/instances/admins/sign-in/", {"email": admin.email, "password": PASSWORD})
        assert "error_code" not in response["Location"]
        assert email.call_args.args[:2] == ("god-mode-sign-in", admin.email)

    def test_repeats_are_logged_but_emailed_once_per_window(self):
        with (
            mock.patch.object(security_alert_email, "delay") as email,
            mock.patch.object(security_alerts.logger, "warning") as log,
        ):
            for _ in range(3):
                security_alerts.alert("account-locked", account="Someone@Example.com")
            security_alerts.alert("account-locked", account="other@example.com")
        assert log.call_count == 4
        assert [call.args[1] for call in email.call_args_list] == ["someone@example.com", "other@example.com"]

    def test_an_alert_never_breaks_the_request(self):
        with mock.patch.object(security_alert_email, "delay", side_effect=ConnectionError("broker down")):
            security_alerts.alert("god-mode-sign-in", account="a@example.com")  # doesn't raise

    @pytest.mark.django_db
    def test_the_email_goes_to_the_instance_admins_with_escaped_details(self, instance):
        admin = make_user("admin")
        InstanceAdmin.objects.create(user=admin, role=20, instance=instance)
        make_user("bystander")
        configuration = ("smtp.test", "", "", "587", "1", "0", "Eaglelion <no-reply@example.com>")
        with (
            mock.patch("plane.bgtasks.security_alert_task.get_email_configuration", return_value=configuration),
            mock.patch(
                "plane.bgtasks.security_alert_task.get_connection",
                return_value=get_connection("django.core.mail.backends.locmem.EmailBackend"),
            ),
        ):
            security_alert_email("account-locked", "<b>x</b>@example.com", "203.0.113.9", "curl", {"failures": 10})
        assert len(mail.outbox) == 1
        message = mail.outbox[0]
        assert message.to == [admin.email]
        assert message.subject == "[Eaglelion security] Account locked after repeated wrong passwords"
        assert "203.0.113.9" in message.body
        html = message.alternatives[0][0]
        assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html
