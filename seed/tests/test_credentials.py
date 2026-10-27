"""The seed accounts' sign-in details: seed/credentials.md, on this machine only, never Vault."""

import shutil
import stat
import subprocess
import sys
from io import StringIO
from pathlib import Path
from unittest import mock

import pytest
from django.core.management import call_command

from plane.db.models import User
from plane.utils.user_audit import get_password_policy_error

from seed.data import eaglelion
from seed.lib import credentials

SEED_DIR = Path(credentials.__file__).resolve().parents[1]


@pytest.mark.unit
class TestCredentialsFile:
    def test_written_for_its_owner_only_and_read_back(self, credentials_file):
        store = credentials.Credentials()
        password = store.password("Abel.Mekonnen@demo.eaglelion.test", "Abel Mekonnen", "eaglelion-tech", "Member")
        store.add_workspace("abel.mekonnen@demo.eaglelion.test", "star-pay")
        store.add_workspace("someone@else.test", "star-pay")  # not a seed account: never written
        store.save()

        assert stat.S_IMODE(credentials_file.stat().st_mode) == 0o600
        text = credentials_file.read_text()
        assert text.startswith("# Seed accounts") and "Local only" in text and "someone@else.test" not in text
        row = credentials.load()["abel.mekonnen@demo.eaglelion.test"]
        assert row == {
            "Name": "Abel Mekonnen",
            "Email": "abel.mekonnen@demo.eaglelion.test",
            "Workspaces": "eaglelion-tech, star-pay",
            "Role": "Member",
            "Password": password,
        }

    def test_passwords_meet_the_policy_and_stay_the_same(self, credentials_file):
        store = credentials.Credentials()
        first = store.password("a@demo.eaglelion.test")
        assert get_password_policy_error(first) is None and "|" not in first and "`" not in first
        store.save()
        assert credentials.Credentials().password("a@demo.eaglelion.test") == first
        assert credentials.remove() and not credentials_file.exists() and not credentials.remove()

    def test_it_is_git_ignored(self):
        if shutil.which("git") is None or not (SEED_DIR.parent / ".git").exists():
            pytest.skip("not in a git checkout (the test stack mounts seed/ on its own)")
        ignored = subprocess.run(
            ["git", "-C", str(SEED_DIR.parent), "check-ignore", "-q", "seed/credentials.md"], check=False
        )
        assert ignored.returncode == 0

    def test_no_seed_code_talks_to_vault(self):
        for path in SEED_DIR.rglob("*"):
            if path.suffix in {".py", ".sh"} and "tests" not in path.parts:
                text = path.read_text()
                assert "vaultlib" not in text and "seed-accounts" not in text, path
                # the wrappers only read the app's settings through vault-run.py
                assert "env-to-vault" not in text and "setup.py" not in text, path


@pytest.mark.unit
@pytest.mark.django_db
class TestSeedAccounts:
    @pytest.fixture(autouse=True)
    def outside_world(self):
        with (
            mock.patch("plane.bgtasks.time_tracking_signals.enqueue"),
            mock.patch("seed.management.commands.seed_eaglelion.S3Storage") as storage,
            mock.patch("seed.lib.profile_pictures.download_portrait", return_value=b"\xff\xd8jpeg"),
            # nothing may write to Vault: any use of its client fails the test
            mock.patch.dict(sys.modules, {"vaultlib": mock.Mock(side_effect=AssertionError("Vault was used"))}),
        ):
            storage.return_value.upload_file.return_value = True
            yield sys.modules["vaultlib"]

    def test_every_new_seed_account_gets_its_own_password_in_the_file(self, credentials_file, outside_world):
        call_command("seed_eaglelion", stdout=StringIO())
        accounts = credentials.load()
        emails = {eaglelion.user_email(first, last) for first, last, *_ in eaglelion.USERS}
        assert set(accounts) == emails
        for email in emails:
            user = User.objects.get(email=email)
            assert user.check_password(accounts[email]["Password"]) and user.is_password_change_required
        assert len({row["Password"] for row in accounts.values()}) == len(emails)
        assert not outside_world.mock_calls

        # running again, even on an empty database, reuses the same passwords
        text = credentials_file.read_text()
        User.objects.filter(email__in=emails).delete()
        call_command("seed_eaglelion", stdout=StringIO())
        assert credentials_file.read_text() == text
        assert all(User.objects.get(email=e).check_password(accounts[e]["Password"]) for e in emails)

    def test_an_existing_account_is_never_given_a_password(self, credentials_file):
        owner = eaglelion.user_email("Kidus", "Paulos")
        User.objects.create(email=owner, username="kidus", first_name="Kidus")
        call_command("seed_eaglelion", stdout=StringIO())
        assert owner not in credentials.load()

    def test_a_given_password_is_used_and_written_down(self, credentials_file):
        call_command("seed_eaglelion", password="Given-Passw0rd!", stdout=StringIO())
        assert {row["Password"] for row in credentials.load().values()} == {"Given-Passw0rd!"}
