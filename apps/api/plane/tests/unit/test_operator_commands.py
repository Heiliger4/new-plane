"""The commands operators run by hand (and the ones the containers run on start)."""

import json
from io import StringIO
from unittest import mock
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from plane.db.models import (
    Description,
    Issue,
    IssueComment,
    IssueSequence,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration
from plane.utils.telegram.client import TelegramError

STRONG = "v8#Lq!mZ2r@Kp9wX"


def run(name, *args, inputs=None, **options):
    out, err = StringIO(), StringIO()
    with mock.patch("builtins.input", side_effect=list(inputs or [])):
        call_command(name, *args, stdout=out, stderr=err, **options)
    return out.getvalue() + err.getvalue()


def person(email=None, **extra):
    uid = uuid4().hex[:8]
    return User.objects.create(email=email or f"op-{uid}@eaglelionsystems.com", username=f"op_{uid}", **extra)


@pytest.mark.unit
class TestAccounts:
    @pytest.mark.django_db
    def test_activate_user(self):
        user = person(is_active=False)
        assert "activated" in run("activate_user", user.email)
        assert User.objects.get(pk=user.pk).is_active
        with pytest.raises(CommandError):
            run("activate_user", "nobody@eaglelionsystems.com")

    @pytest.mark.django_db
    def test_reset_password(self):
        user = person()
        with mock.patch("getpass.getpass", side_effect=[STRONG, STRONG]):
            assert "updated" in run("reset_password", user.email)
        assert User.objects.get(pk=user.pk).check_password(STRONG)
        for typed in (["a", "b"], ["", ""]):
            with mock.patch("getpass.getpass", side_effect=typed):
                run("reset_password", user.email)
        assert User.objects.get(pk=user.pk).check_password(STRONG)
        with mock.patch("getpass.getpass", side_effect=["password", "password"]):
            with pytest.raises(CommandError):
                run("reset_password", user.email)
        assert "does not exists" in run("reset_password", "nobody@eaglelionsystems.com")

    @pytest.mark.django_db
    def test_create_instance_admin(self):
        Instance.objects.all().delete()
        instance = Instance.objects.create(
            instance_name="T", instance_id=uuid4().hex, current_version="1", last_checked_at=timezone.now()
        )
        user = person()
        assert "Successfully" in run("create_instance_admin", user.email)
        assert InstanceAdmin.objects.filter(user=user, instance=instance).exists()
        with pytest.raises(CommandError):
            run("create_instance_admin", user.email)  # already an admin
        with pytest.raises(CommandError):
            run("create_instance_admin", "nobody@eaglelionsystems.com")


@pytest.mark.unit
class TestMembership:
    @pytest.fixture
    def project(self, workspace, create_user):
        return Project.objects.create(name="Ops", identifier="OPS", workspace=workspace, created_by=create_user)

    @pytest.mark.django_db
    def test_add_to_project_defaults_to_member(self, project, workspace):
        user = person()
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        run("create_project_member", project_id=str(project.id), user_email=user.email)
        assert ProjectMember.objects.get(project=project, member=user).role == 15
        run("create_project_member", project_id=str(project.id), user_email=user.email, role=20)
        assert ProjectMember.objects.get(project=project, member=user).role == 20

    @pytest.mark.django_db
    def test_add_to_project_refusals(self, project, workspace):
        guest = person()
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        outsider = person()
        assert "only be a project guest" in run(
            "create_project_member", project_id=str(project.id), user_email=guest.email, role=20
        )
        assert "Role must be" in run(
            "create_project_member", project_id=str(project.id), user_email=guest.email, role=7
        )
        assert "not member" in run("create_project_member", project_id=str(project.id), user_email=outsider.email)
        assert "Project not found" in run("create_project_member", project_id=str(uuid4()), user_email=guest.email)
        assert "User not found" in run(
            "create_project_member", project_id=str(project.id), user_email="x@eaglelionsystems.com"
        )
        assert "required" in run("create_project_member", user_email=guest.email)
        assert "required" in run("create_project_member", project_id=str(project.id))
        assert not ProjectMember.objects.filter(member__in=[guest, outsider]).exists()

    @pytest.mark.django_db
    def test_reactivate_workspace_member(self, project, workspace):
        user = person(is_active=False)
        member = WorkspaceMember.objects.create(workspace=workspace, member=user, role=15, is_active=False)
        ProjectMember.objects.create(project=project, member=user, role=15, is_active=False)
        out = run("reactivate_workspace_member", workspace.slug, user.email.upper())
        assert "reactivated" in out and "remain inactive" in out and "activate_user" in out
        assert WorkspaceMember.objects.get(pk=member.pk).is_active
        assert "already an active member" in run("reactivate_workspace_member", workspace.slug, user.email)
        for args in (
            (workspace.slug, "nobody@eaglelionsystems.com"),
            ("no-such-ws", user.email),
            (workspace.slug, person().email),
        ):
            with pytest.raises(CommandError):
                run("reactivate_workspace_member", *args)

    @pytest.mark.django_db
    def test_deleted_workspace_slug_is_freed(self, create_user):
        ws = Workspace.objects.create(name="Gone", slug="gone-ws", owner=create_user)
        assert "not deleted" in run("update_deleted_workspace_slug", "gone-ws")
        Workspace.objects.filter(pk=ws.pk).update(deleted_at=timezone.now())
        assert "Would update" in run("update_deleted_workspace_slug", "gone-ws", dry_run=True)
        assert Workspace.all_objects.get(pk=ws.pk).slug == "gone-ws"
        assert "Updated" in run("update_deleted_workspace_slug", "gone-ws")
        new_slug = Workspace.all_objects.get(pk=ws.pk).slug
        assert new_slug.startswith("gone-ws__")
        assert "already has a timestamp" in run("update_deleted_workspace_slug", new_slug)
        assert "not found" in run("update_deleted_workspace_slug", "never-existed")


@pytest.mark.unit
class TestDataRepairs:
    @pytest.mark.django_db
    def test_duplicate_work_item_numbers_are_renumbered(self, workspace, create_user):
        project = Project.objects.create(name="Dup", identifier="DUP", workspace=workspace, created_by=create_user)
        state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
        first = Issue.objects.create(name="A", project=project, state=state)
        second = Issue.objects.create(name="B", project=project, state=state)
        Issue.objects.filter(pk=second.pk).update(sequence_id=first.sequence_id)
        out = run("fix_duplicate_sequences", f"DUP-{first.sequence_id}", inputs=[workspace.slug])
        assert "updated successfully" in out
        numbers = sorted(Issue.objects.filter(project=project).values_list("sequence_id", flat=True))
        # the duplicate moved past the highest number in use; the other keeps its own
        assert numbers == [first.sequence_id, IssueSequence.objects.filter(project=project).count() + 1]

    @pytest.mark.django_db
    def test_duplicate_repair_refusals(self, workspace):
        for identifier in ("DUP", "DUP-x", "NONE-1"):
            with pytest.raises(CommandError):
                run("fix_duplicate_sequences", identifier, inputs=[workspace.slug])
        with pytest.raises(CommandError):
            run("fix_duplicate_sequences", "DUP-1", inputs=[""])

    @pytest.mark.django_db
    def test_comments_get_a_description(self, workspace, create_user):
        project = Project.objects.create(name="Com", identifier="COM", workspace=workspace, created_by=create_user)
        state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
        issue = Issue.objects.create(name="A", project=project, state=state)
        comment = IssueComment.objects.create(issue=issue, project=project, comment_html="<p>hi</p>", actor=create_user)
        IssueComment.objects.filter(pk=comment.pk).update(description=None)
        assert "Successfully" in run("copy_issue_comment_to_description")
        copied = IssueComment.objects.get(pk=comment.pk).description_id
        assert copied and Description.objects.get(pk=copied).description_html == "<p>hi</p>"

    @pytest.mark.django_db
    def test_version_backfills_are_queued(self):
        with mock.patch("plane.db.management.commands.sync_issue_version.schedule_issue_version.delay") as job:
            run("sync_issue_version", inputs=["100", "5"])
        job.assert_called_once_with(batch_size="100", countdown=5)
        target = "plane.db.management.commands.sync_issue_description_version.schedule_issue_description_version.delay"
        with mock.patch(target) as job:
            run("sync_issue_description_version", inputs=["100", "5"])
        job.assert_called_once()


@pytest.mark.unit
class TestStartup:
    @pytest.mark.django_db
    def test_register_instance(self, monkeypatch):
        Instance.objects.all().delete()
        monkeypatch.setenv("APP_VERSION", "v9.9.9")
        assert "Instance registered" in run("register_instance", "sig")
        instance = Instance.objects.get()
        assert instance.current_version == "v9.9.9" and instance.instance_name == "Eaglelion"
        monkeypatch.delenv("APP_VERSION")
        assert "already registered" in run("register_instance", "sig")
        assert Instance.objects.count() == 1

    @pytest.mark.django_db
    def test_configure_instance(self, monkeypatch):
        monkeypatch.setenv("SECRET_KEY", "test-secret-key-" + "x" * 40)
        InstanceConfiguration.objects.all().delete()
        out = run("configure_instance")
        assert "loaded" in out
        assert InstanceConfiguration.objects.exists()
        assert "already exists" in run("configure_instance")
        monkeypatch.delenv("SECRET_KEY", raising=False)
        with pytest.raises(CommandError):
            run("configure_instance")

    @pytest.mark.django_db
    def test_waiting_for_the_database_and_migrations(self):
        assert "Database available" in run("wait_for_db")
        with (
            mock.patch(
                "plane.db.management.commands.wait_for_migrations.Command._pending_migrations",
                side_effect=[True, False],
            ),
            mock.patch("plane.db.management.commands.wait_for_migrations.time.sleep") as sleep,
        ):
            out = run("wait_for_migrations")
        assert "Waiting" in out and "No migrations Pending" in out
        sleep.assert_called_once()

    def test_clear_cache(self):
        cache.set("op-key", "x")
        assert "for key" in run("clear_cache", key="op-key")
        assert cache.get("op-key") is None
        assert "Cache Cleared" in run("clear_cache")
        with mock.patch("plane.db.management.commands.clear_cache.cache.clear", side_effect=RuntimeError):
            assert "Failed" in run("clear_cache")

    @pytest.mark.django_db
    def test_test_email(self):
        with mock.patch(
            "plane.db.management.commands.test_email.get_email_configuration",
            return_value=("localhost", "", "", "25", "0", "0", "noreply@eaglelion.local"),
        ):
            with mock.patch("plane.db.management.commands.test_email.EmailMultiAlternatives.send") as send:
                assert "successfully sent" in run("test_email", "ops@eaglelion.local")
            send.assert_called_once()
            with mock.patch(
                "plane.db.management.commands.test_email.EmailMultiAlternatives.send", side_effect=OSError("down")
            ):
                assert "could not be delivered" in run("test_email", "ops@eaglelion.local")


def client_error(code):
    return ClientError({"Error": {"Code": code, "Message": code}}, "op")


@pytest.mark.unit
class TestBuckets:
    def client(self):
        return mock.patch("plane.db.management.commands.create_bucket.boto3.client")

    def test_create_bucket(self, monkeypatch):
        monkeypatch.setenv("AWS_S3_BUCKET_NAME", "uploads")
        with self.client() as make:
            assert "exists" in run("create_bucket")
            make.return_value.head_bucket.side_effect = client_error("404")
            assert "created successfully" in run("create_bucket")
            make.return_value.create_bucket.assert_called_once_with(Bucket="uploads")
            make.return_value.create_bucket.side_effect = client_error("500")
            assert "Failed to create" in run("create_bucket")
            make.return_value.head_bucket.side_effect = client_error("403")
            assert "forbidden" in run("create_bucket")
            make.return_value.head_bucket.side_effect = client_error("500")
            assert "Failed to check" in run("create_bucket")
            make.return_value.head_bucket.side_effect = RuntimeError("boom")
            assert "An error occurred" in run("create_bucket")

    def test_bucket_check_never_makes_files_public(self, monkeypatch):
        monkeypatch.setenv("AWS_S3_BUCKET_NAME", "uploads")
        with mock.patch("plane.db.management.commands.update_bucket.boto3.client") as make:
            s3 = make.return_value
            out = run("update_bucket")
            assert "has the permissions" in out and "not changed" in out
            s3.put_bucket_policy.assert_not_called()
            s3.delete_object.assert_called_once()

            s3.put_object.side_effect = client_error("AccessDenied")
            s3.get_object.side_effect = client_error("NoSuchKey")
            out = run("update_bucket")
            assert "s3:PutObject: denied" in out and "missing" in out
            s3.put_bucket_policy.assert_not_called()

            s3.head_bucket.side_effect = client_error("404")
            assert "does not exist" in run("update_bucket")
            s3.head_bucket.side_effect = client_error("403")
            assert "can't be reached" in run("update_bucket")

    def test_bucket_check_needs_a_bucket_name(self, monkeypatch):
        monkeypatch.delenv("AWS_S3_BUCKET_NAME", raising=False)
        assert "Please set" in run("update_bucket")


@pytest.mark.unit
class TestTelegram:
    BOT = "plane.db.management.commands.telegram_bot"
    HOOK = "plane.db.management.commands.telegram_webhook"

    def test_bot_is_off_without_a_token(self):
        with mock.patch(f"{self.BOT}.is_configured", return_value=False):
            assert "is off" in run("telegram_bot", once=True)
        with mock.patch(f"{self.HOOK}.is_configured", return_value=False):
            with pytest.raises(CommandError):
                run("telegram_webhook", "info")

    def test_bot_handles_waiting_updates_once(self):
        updates = [{"update_id": 7, "message": {}}, {"update_id": 8, "message": {}}]
        with (
            mock.patch(f"{self.BOT}.is_configured", return_value=True),
            mock.patch(f"{self.BOT}.configure_bot"),
            mock.patch(f"{self.BOT}.call", return_value=updates),
            mock.patch(f"{self.BOT}.handle_update", side_effect=[["reply"], RuntimeError("bad")]),
            mock.patch("plane.bgtasks.telegram_task.send_telegram_reply.delay") as reply,
        ):
            out = run("telegram_bot", once=True)
        reply.assert_called_once_with("reply")
        assert "Update not handled" in out
        assert cache.get("telegram:poll-offset") == 9
        cache.delete("telegram:poll-offset")

    def test_bot_reports_telegram_being_unreachable(self):
        with (
            mock.patch(f"{self.BOT}.is_configured", return_value=True),
            mock.patch(f"{self.BOT}.configure_bot"),
            mock.patch(f"{self.BOT}.call", side_effect=TelegramError("network", "down")),
        ):
            assert "not reachable" in run("telegram_bot", once=True)

    def test_webhook_actions(self, settings):
        settings.TELEGRAM_WEBHOOK_SECRET = "s" * 32
        with (
            mock.patch(f"{self.HOOK}.is_configured", return_value=True),
            mock.patch(f"{self.HOOK}.configure_bot") as configure,
            mock.patch(f"{self.HOOK}.call", return_value={"url": "https://x", "pending_update_count": 0}) as call,
        ):
            assert "Webhook set" in run("telegram_webhook", "set", "https://eaglelion.example.com/")
            assert call.call_args.args[1]["url"] == "https://eaglelion.example.com/api/telegram/webhook/"
            configure.assert_called_once_with(force=True)
            assert "url: https://x" in run("telegram_webhook", "info")
            assert "deleted" in run("telegram_webhook", "delete")
            assert "Logged out" in run("telegram_webhook", "logout-cloud")
            with pytest.raises(CommandError):
                run("telegram_webhook", "set", "http://insecure.example.com")
            settings.TELEGRAM_WEBHOOK_SECRET = "short"
            with pytest.raises(CommandError):
                run("telegram_webhook", "set", "https://eaglelion.example.com")
            call.side_effect = TelegramError("http", "bad request")
            with pytest.raises(CommandError):
                run("telegram_webhook", "info")


@pytest.mark.unit
class TestDevelopmentTools:
    @pytest.mark.django_db
    def test_postman_export_writes_a_valid_collection(self, tmp_path):
        run("export_postman_collection", out=str(tmp_path))
        collection = json.loads((tmp_path / "Eaglelion-API.postman_collection.json").read_text())
        environment = json.loads((tmp_path / "Eaglelion-Local.postman_environment.json").read_text())
        assert collection["info"]["schema"].endswith("/v2.1.0/collection.json")
        assert len(collection["item"]) > 5
        names = {value["key"] for value in environment["values"]}
        assert {"baseUrl", "email", "password"} <= names
        # no secret values are written into the files
        assert all(not value.get("value") for value in environment["values"] if value["key"] in {"password", "apiKey"})


@pytest.mark.unit
class TestPurgeDeletedMembers:
    """Accounts deleted from the portal are erased only with --yes, and only when they are in no workspace."""

    @pytest.fixture
    def people(self, db):
        owner = User.objects.create(email=f"own-{uuid4().hex[:6]}@eaglelionsystems.com", username=uuid4().hex)
        workspace = Workspace.objects.create(name="W", owner=owner, slug=f"w-{uuid4().hex[:6]}")
        other = Workspace.objects.create(name="O", owner=owner, slug=f"o-{uuid4().hex[:6]}")

        def member(name, *, deleted, active_account, also_in_other=False):
            user = User.objects.create(
                email=f"{name}-{uuid4().hex[:6]}@eaglelionsystems.com", username=uuid4().hex, is_active=active_account
            )
            row = WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
            if deleted:
                WorkspaceMember.objects.filter(pk=row.pk).update(is_active=False, deleted_at=timezone.now())
            if also_in_other:
                WorkspaceMember.objects.create(workspace=other, member=user, role=15)
            return user

        return {
            "gone": member("gone", deleted=True, active_account=False),
            "elsewhere": member("elsewhere", deleted=True, active_account=True, also_in_other=True),
            "suspended": member("susp", deleted=False, active_account=True),
        }

    def test_dry_run_lists_and_changes_nothing(self, people):
        output = run("purge_deleted_members")
        assert people["gone"].email in output and "Dry run" in output
        assert people["elsewhere"].email not in output and people["suspended"].email not in output
        assert User.objects.filter(pk=people["gone"].pk).exists()

    def test_yes_erases_only_the_deleted_accounts(self, people):
        output = run("purge_deleted_members", yes=True)
        assert "Erased 1 account" in output
        assert not User.objects.filter(pk=people["gone"].pk).exists()
        assert not WorkspaceMember.all_objects.filter(member_id=people["gone"].pk).exists()
        assert User.objects.filter(pk=people["elsewhere"].pk).exists()
        assert User.objects.filter(pk=people["suspended"].pk).exists()
        assert "Nobody to erase" in run("purge_deleted_members", yes=True)

    def test_only_the_given_emails(self, people):
        output = run("purge_deleted_members", email=["nobody@eaglelionsystems.com"], yes=True)
        assert "Nobody to erase" in output
        assert User.objects.filter(pk=people["gone"].pk).exists()
