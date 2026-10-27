"""`manage.py seed_cleanup`: everything the seeds added goes, real work stays, and a dry run changes nothing."""

import uuid
from io import StringIO
from unittest import mock

import pytest
from django.apps import apps
from django.core.management import CommandError, call_command
from django.utils import timezone

from plane.db.models import (
    BotTypeEnum,
    FileAsset,
    Intake,
    Issue,
    Label,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    State,
    User,
    Workspace,
    WorkspaceActivityLog,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin

from seed.data import demo_workspaces as demo
from seed.data import eaglelion
from seed.lib.cleanup import SEED_SOURCES, Cleanup
from seed.tasks.workspace_seed import workspace_seed

SEEDED_APPS = ("db", "license")
SEED_SLUGS = {spec["slug"] for spec in eaglelion.WORKSPACES} | {demo.EAGLELION["slug"], demo.STAR_PAY["slug"]}
OWNER_EMAIL = demo.OWNER_EMAIL


def row_counts():
    return {
        model._meta.label: model._base_manager.count()
        for app_label in SEEDED_APPS
        for model in apps.get_app_config(app_label).get_models()
    }


def cleanup(*args, **options):
    out = StringIO()
    call_command("seed_cleanup", *args, stdout=out, stderr=out, **options)
    return out.getvalue()


@pytest.fixture(autouse=True)
def outside_world():
    """No background jobs, downloads or object storage in tests: uploads succeed, deletions are recorded."""
    with (
        mock.patch("plane.bgtasks.time_tracking_signals.enqueue"),
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("seed.management.commands.seed_eaglelion.S3Storage") as seed_storage,
        mock.patch("seed.management.commands.seed_profile_pictures.S3Storage", new=seed_storage),
        mock.patch("seed.lib.profile_pictures.download_portrait", return_value=b"\xff\xd8jpeg"),
        mock.patch("plane.settings.storage.S3Storage") as cleanup_storage,
    ):
        seed_storage.return_value.upload_file.return_value = True
        cleanup_storage.return_value.delete_files.return_value = True
        yield cleanup_storage.return_value


@pytest.fixture
def instance(db):
    return Instance.objects.create(
        instance_name="Test",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.fixture
def real(workspace, create_user):
    """Real work: a project with a work item and a page, an uploaded avatar and an activity log entry."""
    project = Project.objects.create(name="Real", identifier="REAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    for index, (name, group) in enumerate(
        [("Backlog", "backlog"), ("Todo", "unstarted"), ("In Progress", "started"), ("Done", "completed"),
         ("Cancelled", "cancelled"), ("Triage", "triage")]
    ):  # fmt: skip
        State.objects.create(name=name, group=group, project=project, sequence=index, default=group == "unstarted")
    Label.objects.create(name="bug", project=project)
    Label.objects.create(name="security", project=project)
    Intake.objects.create(name="Intake", project=project, is_default=True)
    issue = Issue.objects.create(project=project, name="Real work")
    page = Page.objects.create(workspace=workspace, name="Real notes", owned_by=create_user)
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    avatar = FileAsset.objects.create(
        attributes={"name": "me.png"},
        asset=f"{uuid.uuid4().hex}-me.png",
        user=create_user,
        entity_type=FileAsset.EntityTypeContext.USER_AVATAR,
    )
    User.objects.filter(pk=create_user.pk).update(avatar_asset=avatar)
    log = WorkspaceActivityLog.objects.create(
        workspace=workspace, actor=create_user, action="create", resource_type="project", method="POST", path="/x",
        status_code=201, user_agent="Mozilla/5.0",
    )  # fmt: skip
    return {"workspace": workspace, "user": create_user, "project": project, "issue": issue, "page": page,
            "avatar": avatar, "log": log}  # fmt: skip


@pytest.fixture
def seeded(instance, real):
    """Every seed that runs without the app's API, on top of the real work."""
    call_command("seed_eaglelion", stdout=StringIO())
    workspace_seed(real["workspace"].id)  # the starter project a new workspace gets
    call_command("seed_activity_log", workspace=real["workspace"].slug, days=3, stdout=StringIO())
    call_command("seed_project_scenarios", project="REAL", workspace=real["workspace"].slug, stdout=StringIO())
    return real


def seeded_emails():
    return {eaglelion.user_email(first, last) for first, last, *_ in eaglelion.USERS} - {OWNER_EMAIL}


def assert_no_seed_data_left():
    assert not Workspace.all_objects.filter(slug__in=SEED_SLUGS).exists()
    assert not Issue.all_objects.filter(external_source__in=SEED_SOURCES).exists()
    assert not User.objects.filter(is_bot=True, bot_type=BotTypeEnum.WORKSPACE_SEED).exists()
    assert not Project.all_objects.filter(created_by__is_bot=True).exists()
    assert not WorkspaceActivityLog.objects.filter(user_agent__startswith="Eaglelion sample data").exists()
    assert not FileAsset.all_objects.filter(asset__startswith="user-").exists()
    seed_people = {eaglelion.user_email(first, last) for first, last, *_ in eaglelion.USERS} - {OWNER_EMAIL}
    assert not User.objects.filter(email__in=seed_people).exists()
    assert not User.objects.filter(email__endswith=f"@{demo.DEMO_DOMAIN}").exists()


def assert_real_work_intact(real):
    for key in ("workspace", "user", "project", "issue", "page", "avatar", "log"):
        assert type(real[key])._base_manager.filter(pk=real[key].pk).exists(), key
    assert User.objects.get(pk=real["user"].pk).avatar_asset_id == real["avatar"].pk
    assert State._base_manager.filter(project=real["project"]).count() == 6
    # the owner keeps their account, without the seed's pictures
    owner = User.objects.get(email=OWNER_EMAIL)
    assert owner.avatar_asset_id is None and owner.cover_image_asset_id is None


@pytest.mark.unit
@pytest.mark.django_db
class TestSeedCleanup:
    def test_a_dry_run_lists_everything_and_changes_nothing(self, seeded):
        before = row_counts()
        out = cleanup()
        assert row_counts() == before
        assert "Would remove" in out and "Nothing was changed" in out
        for slug in (spec["slug"] for spec in eaglelion.WORKSPACES):
            assert slug in out
        assert "test-workspace/REAL" in out  # its scenario samples
        assert "create_dummy_data" in out  # what it can't tell apart is said, not guessed

    def test_delete_removes_every_seed_and_keeps_real_work(self, seeded, outside_world):
        cleanup(delete=True, no_input=True)
        assert_no_seed_data_left()
        assert_real_work_intact(seeded)
        # the scenario samples and the starter project are gone from the real workspace, its own project stays
        assert list(Project.all_objects.filter(workspace=seeded["workspace"])) == [seeded["project"]]
        assert list(Issue.all_objects.filter(workspace=seeded["workspace"])) == [seeded["issue"]]
        assert list(WorkspaceActivityLog.objects.all()) == [seeded["log"]]
        # the seed's stored files were deleted from object storage too, never the real avatar
        deleted = [key for call in outside_world.delete_files.call_args_list for key in call.args[0]]
        assert any(key.startswith("user-") for key in deleted)  # the seed's portraits and covers
        assert seeded["avatar"].asset.name not in deleted

    def test_the_seed_accounts_sign_in_details_go_too(self, instance, real, credentials_file):
        # as on a real install: the owner's account is there before anything is seeded
        User.objects.create(email=OWNER_EMAIL, username=uuid.uuid4().hex, first_name="Kidus")
        call_command("seed_eaglelion", stdout=StringIO())
        assert credentials_file.exists()
        out = cleanup(delete=True, no_input=True)
        assert "seed/credentials.md: removed" in out and not credentials_file.exists()
        assert not User.objects.filter(email__in=seeded_emails()).exists()

    def test_the_owner_keeps_their_row_in_the_credentials_file(self, workspace, create_user, credentials_file):
        from seed.lib import credentials

        call_command("seed_eaglelion", stdout=StringIO())  # on an empty instance it makes the owner's account too
        assert OWNER_EMAIL in credentials.load()
        cleanup(delete=True, no_input=True)
        assert set(credentials.load()) == {OWNER_EMAIL}
        assert User.objects.filter(email=OWNER_EMAIL).exists()

    def test_a_second_run_finds_nothing(self, seeded):
        cleanup(delete=True, no_input=True)
        before = row_counts()
        out = cleanup(delete=True, no_input=True)
        assert "There is no seed data to remove" in out
        assert row_counts() == before
        assert not sum(Cleanup().run(dry_run=True).removed.values())

    def test_seed_workspaces_with_real_work_are_kept(self, seeded):
        starpay = Workspace.objects.get(slug="starpay")
        WorkspaceMember.objects.create(workspace=starpay, member=seeded["user"], role=15)
        netflix = Project.objects.get(identifier=eaglelion.NETFLIX["identifier"])
        Issue.objects.create(project=netflix, name="Real bug found in the Netflix project")

        out = cleanup(delete=True, no_input=True)
        assert "workspace starpay: 1 members who aren't seed accounts" in out
        assert "eaglelion-system-technology" in out and "work items no seed made" in out
        assert Workspace.objects.filter(slug="starpay").exists()
        # in the kept workspace only what is still all seed data goes: Netflix (real work) stays, the empty
        # seed projects go, and so does every seed-marked work item outside it
        main = Workspace.objects.get(slug=eaglelion.PROJECT_WORKSPACE)
        assert list(Project.objects.filter(workspace=main).values_list("identifier", flat=True)) == ["NFLX"]
        assert Workspace.objects.filter(slug="choice").exists() is False
        # no seed account can sign in any more; those the kept Netflix work belongs to (it would go with them)
        # stay for it, without a password, and are listed
        assert not [u for u in User.objects.filter(email__in=seeded_emails()) if u.is_active or u.has_usable_password()]
        assert "signing in is turned off" in out
        assert User.objects.filter(email__in=seeded_emails()).count() < len(seeded_emails())

    def test_a_starter_project_someone_worked_in_is_kept(self, workspace, create_user):
        workspace_seed(workspace.id)
        starter = Project.objects.get(workspace=workspace, created_by__is_bot=True)
        Issue.objects.create(project=starter, name="My first real task", created_by=create_user)
        out = cleanup(delete=True, no_input=True)
        assert f"starter project test-workspace/{starter.identifier}: people have worked in it" in out
        assert Project.objects.filter(pk=starter.pk).exists()
        assert User.objects.filter(is_bot=True, bot_type=BotTypeEnum.WORKSPACE_SEED).exists()  # it made the project

    def test_only_some_categories(self, seeded):
        cleanup(delete=True, no_input=True, only="activity,starter")
        assert not WorkspaceActivityLog.objects.filter(user_agent__startswith="Eaglelion sample data").exists()
        assert not Project.objects.filter(created_by__is_bot=True).exists()
        assert Workspace.objects.filter(slug__in=SEED_SLUGS).count() == len(eaglelion.WORKSPACES)
        with pytest.raises(CommandError):
            cleanup(only="everything")

    def test_deleting_needs_a_confirmation(self, seeded):
        before = row_counts()
        with mock.patch("sys.stdin.isatty", return_value=False), pytest.raises(CommandError):
            cleanup(delete=True)
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.input", return_value="no"):
            with pytest.raises(CommandError):
                cleanup(delete=True)
        assert row_counts() == before
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.input", return_value="delete"):
            cleanup(delete=True)
        assert_no_seed_data_left()

    def test_storage_failures_dont_undo_the_database_cleanup(self, seeded, outside_world):
        outside_world.delete_files.side_effect = RuntimeError("storage is down")
        out = cleanup(delete=True, no_input=True)
        assert "Object storage: storage is down" in out
        assert_no_seed_data_left()


@pytest.mark.unit
@pytest.mark.django_db
class TestDemoWorkspacesCleanup:
    @pytest.fixture
    def demo_seeded(self, real):
        instance = Instance.objects.create(
            instance_name="Test",
            instance_id=str(uuid.uuid4()),
            current_version="1.0.0",
            last_checked_at=timezone.now(),
            is_setup_done=True,
        )
        owner = User.objects.create(email=OWNER_EMAIL, username=uuid.uuid4().hex, first_name="Kidus")
        InstanceAdmin.objects.create(instance=instance, user=owner, role=20, is_verified=True)
        from plane.bgtasks.kpi_framework_task import run_kpi_calculation

        with mock.patch(
            "plane.app.views.kpi_framework.workspace.run_kpi_calculation.delay",
            side_effect=lambda run_id, payload: run_kpi_calculation(run_id, payload),
        ):
            call_command("seed_demo_workspaces", no_media=True, stdout=StringIO())
        return real

    @pytest.fixture
    def demo_seeded_later(self, real):
        """The real work and the owner's account, and a function running every seed as seed/run.sh all does."""
        instance = Instance.objects.create(
            instance_name="Test",
            instance_id=str(uuid.uuid4()),
            current_version="1.0.0",
            last_checked_at=timezone.now(),
            is_setup_done=True,
        )
        owner = User.objects.create(email=OWNER_EMAIL, username=uuid.uuid4().hex, first_name="Kidus")
        InstanceAdmin.objects.create(instance=instance, user=owner, role=20, is_verified=True)
        WorkspaceMember.objects.create(workspace=real["workspace"], member=owner, role=20)

        def seed_everything():
            from plane.bgtasks.kpi_framework_task import run_kpi_calculation

            with mock.patch(
                "plane.app.views.kpi_framework.workspace.run_kpi_calculation.delay",
                side_effect=lambda run_id, payload: run_kpi_calculation(run_id, payload),
            ):
                call_command("seed_demo_workspaces", no_media=True, stdout=StringIO())
            call_command("seed_eaglelion", stdout=StringIO())
            call_command(
                "seed_project_scenarios", project="NFLX", workspace="eaglelion-system-technology", stdout=StringIO()
            )
            for slug in ("eaglelion-system-technology", "eaglelion-tech", "star-pay"):
                call_command("seed_activity_log", workspace=slug, stdout=StringIO())
            call_command("seed_profile_pictures", stdout=StringIO())

        return row_counts(), seed_everything

    def test_the_demo_workspaces_and_accounts_go(self, demo_seeded):
        assert User.objects.filter(email__endswith=f"@{demo.DEMO_DOMAIN}").exists()
        cleanup(delete=True, no_input=True)
        assert_no_seed_data_left()
        assert_real_work_intact(demo_seeded)
        assert InstanceAdmin.objects.filter(user__email=OWNER_EMAIL).exists()

    def test_everything_run_sh_all_seeds_is_removed_again(self, demo_seeded_later, credentials_file):
        """seed/run.sh all, then seed/cleanup.sh --delete: the database is back to what it held before."""
        before, seed_everything = demo_seeded_later
        seed_everything()
        assert row_counts() != before
        cleanup(delete=True, no_input=True)
        assert_no_seed_data_left()
        after = row_counts()
        changed = {label: (before[label], after[label]) for label in before if before[label] != after[label]}
        # only the owner's own profile (the app makes one at the first sign-in anyway)
        assert changed == {"db.Profile": (0, 1)}
        assert not User.objects.filter(email__in=seeded_emails()).exists()
        assert not credentials_file.exists()
