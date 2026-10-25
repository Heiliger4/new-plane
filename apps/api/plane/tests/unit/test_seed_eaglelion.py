"""Tests for `manage.py seed_eaglelion`."""

import uuid
from io import StringIO
from unittest import mock

import pytest
from django.apps import apps
from django.core.management import CommandError, call_command
from django.utils import timezone

from plane.db.management.commands import _eaglelion_seed_data as data
from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    AwardImage,
    Cycle,
    CycleIssue,
    DeveloperPointLedger,
    FileAsset,
    KPIDefinition,
    KPIEvaluation,
    Issue,
    IssueAssignee,
    IssueRelation,
    Label,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    ProjectRelease,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin

SEEDED_APPS = ("db", "license")


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.bgtasks.time_tracking_signals.enqueue"):
        yield


@pytest.fixture(autouse=True)
def storage():
    """Profile images go to object storage; record the uploads instead."""
    with (
        mock.patch("plane.db.management.commands.seed_eaglelion.S3Storage") as storage_class,
        # no real downloads in tests
        mock.patch("plane.db.management.commands._profile_pictures.download_portrait", return_value=b"\xff\xd8jpeg"),
    ):
        storage_class.return_value.upload_file.return_value = True
        yield storage_class.return_value


@pytest.fixture
def instance(db):
    return Instance.objects.create(
        instance_name="Old Name",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


def run_seed():
    call_command("seed_eaglelion", stdout=StringIO())


def row_counts():
    return {
        model._meta.label: model._default_manager.count()
        for app_label in SEEDED_APPS
        for model in apps.get_app_config(app_label).get_models()
    }


@pytest.mark.unit
@pytest.mark.django_db
class TestSeedEaglelion:
    def test_weak_password_is_refused_before_anything_is_created(self, instance):
        before = row_counts()

        with pytest.raises(CommandError, match="at least"):
            call_command("seed_eaglelion", password="weak", stdout=StringIO())

        assert row_counts() == before

    def test_builds_the_hierarchy(self, instance):
        run_seed()

        instance.refresh_from_db()
        assert instance.instance_name == data.ORGANIZATION_NAME
        assert InstanceAdmin.objects.filter(instance=instance, user__email="kiduspaulos@eaglelionsystems.com").exists()
        assert set(Workspace.objects.values_list("name", flat=True)) == {w["name"] for w in data.WORKSPACES}
        projects = Project.objects.filter(workspace__slug=data.PROJECT_WORKSPACE)
        assert set(projects.values_list("name", flat=True)) == {"Netflix", "Rouge AI", "Cluely AI"}
        assert Project.objects.exclude(workspace__slug=data.PROJECT_WORKSPACE).count() == 0

    def test_users_are_verified_and_members(self, instance):
        run_seed()

        users = User.objects.filter(email__endswith=f"@{data.EMAIL_DOMAIN}")
        assert users.count() == len(data.USERS)
        assert not users.filter(is_email_verified=False).exists()
        workspace = Workspace.objects.get(slug=data.PROJECT_WORKSPACE)
        assert WorkspaceMember.objects.filter(workspace=workspace).count() == len(data.USERS)

    def test_empty_projects_hold_only_what_project_creation_makes(self, instance):
        run_seed()

        for name in ("Rouge AI", "Cluely AI"):
            project = Project.objects.get(name=name)
            assert list(ProjectMember.objects.filter(project=project).values_list("member__first_name", flat=True)) == [
                "Kidus"
            ]
            assert State.all_state_objects.filter(project=project).count() == 6
            for model in (Issue, Module, Cycle, Label, ProjectTeam, ProjectRelease):
                assert not model.objects.filter(project=project).exists(), (name, model.__name__)

    def test_netflix_is_fully_and_consistently_seeded(self, instance):
        run_seed()

        netflix = Project.objects.get(identifier="NFLX")
        issues = Issue.objects.filter(project=netflix)
        assert issues.count() == len(data.WORK_ITEMS)
        assert Module.objects.filter(project=netflix).count() == len(data.MODULES)
        assert Cycle.objects.filter(project=netflix).count() == len(data.CYCLES)
        assert ProjectTeam.objects.filter(project=netflix).count() == len(data.TEAMSPACES)
        assert IssueRelation.objects.filter(project=netflix).count() == len(data.RELATIONS)
        assert netflix.estimate is not None
        assert not issues.filter(estimate_point__isnull=True).exists()
        assert not issues.filter(type__isnull=True).exists()
        assert ModuleIssue.objects.filter(issue__project=netflix).count() == len(data.WORK_ITEMS)
        # Every link row points inside Netflix
        assert not CycleIssue.objects.filter(issue__project=netflix).exclude(cycle__project=netflix).exists()
        assert not ModuleIssue.objects.filter(issue__project=netflix).exclude(module__project=netflix).exists()
        # Assignees and teamspace members are project members
        member_ids = set(ProjectMember.objects.filter(project=netflix).values_list("member_id", flat=True))
        assert set(IssueAssignee.objects.filter(project=netflix).values_list("assignee_id", flat=True)) <= member_ids
        assert set(ProjectTeamMember.objects.filter(project=netflix).values_list("member_id", flat=True)) <= member_ids
        # Every non-guest person is in exactly one global teamspace, and Netflix's teamspaces are global ones
        # holding only that global team's people
        people = WorkspaceMember.objects.filter(workspace=netflix.workspace, role__gte=15, is_active=True)
        for member_id in people.values_list("member_id", flat=True):
            assert GlobalTeamMember.objects.filter(workspace=netflix.workspace, member_id=member_id).count() == 1
        standard = {"Frontend", "Backend", "Infra", "DBA", "Scrum"}
        assert set(GlobalTeam.objects.filter(workspace=netflix.workspace).values_list("name", flat=True)) == standard
        for team in ProjectTeam.objects.filter(project=netflix):
            assert team.global_team is not None and team.name == team.global_team.name
            team_people = set(ProjectTeamMember.objects.filter(team=team).values_list("member_id", flat=True))
            assert team_people <= set(
                GlobalTeamMember.objects.filter(team=team.global_team).values_list("member_id", flat=True)
            )
        # Done work carries a completion time inside its sprint
        done = issues.filter(state__group="completed")
        assert done.exists() and not done.filter(completed_at__isnull=True).exists()

    def test_second_run_creates_nothing(self, instance):
        run_seed()
        before = row_counts()

        run_seed()

        assert row_counts() == before

    def test_existing_user_is_reused_without_touching_password(self, instance):
        kidus = User.objects.create(
            email="kiduspaulos@eaglelionsystems.com", username="kidus", first_name="Kidus", last_name="Paulos"
        )
        kidus.set_password("Existing#Pass1")
        kidus.save()

        run_seed()

        kidus.refresh_from_db()
        assert kidus.check_password("Existing#Pass1")
        assert kidus.is_email_verified
        assert User.objects.filter(email="kiduspaulos@eaglelionsystems.com").count() == 1


@pytest.mark.django_db
def test_seed_gives_every_user_a_profile_picture_and_cover_once(instance, storage):
    run_seed()
    users = User.objects.filter(email__in=[data.user_email(first, last) for first, last, *_ in data.USERS])
    assert users.count() == len(data.USERS)
    for user in users:
        assert user.avatar_asset is not None and user.avatar_asset.is_uploaded
        assert user.avatar_asset.entity_type == FileAsset.EntityTypeContext.USER_AVATAR
        assert user.cover_image_asset is not None
        assert user.cover_image_asset.entity_type == FileAsset.EntityTypeContext.USER_COVER
    uploads = storage.upload_file.call_count
    assert uploads == 2 * len(data.USERS) + len(data.AWARDS)
    assets = FileAsset.objects.count()

    run_seed()
    assert storage.upload_file.call_count == uploads
    assert FileAsset.objects.count() == assets


@pytest.mark.django_db
def test_seed_keeps_going_when_storage_is_unavailable(instance, storage):
    storage.upload_file.side_effect = Exception("storage down")
    run_seed()
    assert Workspace.objects.exists()
    assert not User.objects.filter(avatar_asset__isnull=False).exists()


def test_generated_images_are_png():
    from plane.db.management.commands._seed_images import gradient_cover_png, initials_avatar_png

    assert initials_avatar_png("Kidus", "Paulos", "seed").startswith(b"\x89PNG")
    assert gradient_cover_png("seed").startswith(b"\x89PNG")


def test_drawn_faces_are_stable_per_person():
    from plane.db.management.commands._seed_images import face_avatar_png

    face = face_avatar_png("hana@example.com", size=48)
    assert face.startswith(b"\x89PNG")
    assert face == face_avatar_png("hana@example.com", size=48)
    assert face != face_avatar_png("dawit@example.com", size=48)


@pytest.mark.django_db
def test_profile_pictures_replace_generated_ones_but_keep_uploads():
    from plane.db.management.commands import _profile_pictures
    from plane.db.models import FileAsset

    class Storage:
        def upload_file(self, *args, **kwargs):
            return True

    plain = User.objects.create(email="plain@eaglelionsystems.com", username="plain", first_name="Hana")
    uploader = User.objects.create(email="uploader@eaglelionsystems.com", username="uploader")
    own = FileAsset.objects.create(
        attributes={"name": "me.jpg"}, asset="workspace/abc-me.jpg", user=uploader, entity_type="USER_AVATAR"
    )
    User.objects.filter(pk=uploader.pk).update(avatar_asset=own)
    uploader.refresh_from_db()
    assert _profile_pictures.has_generated_or_no_avatar(plain)
    assert not _profile_pictures.has_generated_or_no_avatar(uploader)

    # a downloaded portrait becomes the avatar; the person's name picks the photo set
    picker = _profile_pictures.PortraitPicker()
    photo = picker.pick(plain)
    assert photo in _profile_pictures.PORTRAITS["female"]
    with mock.patch.object(_profile_pictures, "download_portrait", return_value=b"\xff\xd8jpeg"):
        assert _profile_pictures.give_picture(plain, Storage(), photo) == "photo"
    plain.refresh_from_db()
    assert plain.avatar_asset.attributes["name"] == "portrait.jpg"
    # offline: a drawn face instead, and generated pictures can always be replaced
    with mock.patch.object(_profile_pictures, "download_portrait", return_value=None):
        assert _profile_pictures.give_picture(plain, Storage(), photo) == "drawn"
    plain.refresh_from_db()
    assert _profile_pictures.has_generated_or_no_avatar(plain)


@pytest.mark.django_db
def test_seed_fills_the_leaderboard_and_employee_of_the_month(instance):
    from plane.utils.performance.leaderboard import build_leaderboard, employee_of_the_month

    run_seed()
    workspace = Workspace.objects.get(slug=data.PROJECT_WORKSPACE)
    assert KPIDefinition.objects.filter(workspace=workspace).count() == len(data.KPIS)
    assert AwardImage.objects.filter(workspace=workspace, is_active=True).count() == len(data.AWARDS)
    completed_months = {
        issue.completed_at.date().replace(day=1)
        for issue in Issue.objects.filter(external_source=data.SEED_SOURCE, completed_at__isnull=False)
    }
    for month in completed_months:
        assert build_leaderboard(workspace.id, month), month
    assert employee_of_the_month(workspace.id, timezone.localdate())[0] is not None

    evaluations, points = KPIEvaluation.objects.count(), DeveloperPointLedger.objects.count()
    assert evaluations and points
    run_seed()
    assert KPIEvaluation.objects.count() == evaluations
    assert DeveloperPointLedger.objects.count() == points
