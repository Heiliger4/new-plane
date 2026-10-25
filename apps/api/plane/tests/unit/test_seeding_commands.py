"""Seeding commands used to fill a development workspace: sample activity log and profile pictures."""

from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from plane.db.management.commands import _profile_pictures as pictures
from plane.db.models import (
    Cycle,
    FileAsset,
    Issue,
    Label,
    Module,
    Project,
    State,
    User,
    WorkspaceActivityLog,
    WorkspaceMember,
)


def run(name, *args, **options):
    out = StringIO()
    call_command(name, *args, stdout=out, stderr=out, **options)
    return out.getvalue()


@pytest.fixture
def filled(db, workspace, create_user):
    WorkspaceMember.objects.get_or_create(workspace=workspace, member=create_user, defaults={"role": 20})
    project = Project.objects.create(name="Seed", identifier="SED", workspace=workspace, created_by=create_user)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    State.objects.create(name="Done", project=project, workspace=workspace, group="completed")
    for n in range(4):
        Issue.objects.create(name=f"Item {n}", project=project, state=state)
    Label.objects.create(name="bug", project=project, workspace=workspace)
    Cycle.objects.create(name="S1", project=project, owned_by=create_user)
    Module.objects.create(name="M1", project=project)
    return workspace


def samples(workspace):
    return WorkspaceActivityLog.objects.filter(workspace=workspace, user_agent__startswith="Eaglelion sample data")


@pytest.mark.unit
class TestSampleActivityLog:
    @pytest.mark.django_db
    def test_fills_and_clears(self, filled):
        out = run("seed_activity_log", workspace=filled.slug, days=30)
        count = samples(filled).count()
        assert count > 30 and str(count) in out
        kinds = set(samples(filled).values_list("resource_type", flat=True))
        assert len(kinds) >= 3  # work items, sign-ins and other resources
        # running again replaces the samples instead of piling up
        run("seed_activity_log", workspace=filled.slug, days=2)
        assert samples(filled).count() < count
        assert "Removed" in run("seed_activity_log", workspace=filled.slug, clear=True)
        assert samples(filled).count() == 0

    @pytest.mark.django_db
    def test_refusals(self, workspace):
        with pytest.raises(CommandError):
            run("seed_activity_log", workspace="no-such-workspace")
        Project.objects.filter(workspace=workspace).delete()
        with pytest.raises(CommandError):
            run("seed_activity_log", workspace=workspace.slug)


@pytest.mark.unit
class TestProfilePictures:
    def storage(self, ok=True):
        fake = mock.MagicMock()
        fake.upload_file.return_value = ok
        return fake

    @pytest.mark.django_db
    def test_everyone_gets_a_picture_except_people_who_uploaded_their_own(self, create_user):
        uploader = User.objects.create(
            email="own@eaglelionsystems.com", username="own_pic", avatar="https://example.com/me.png"
        )
        with (
            mock.patch("plane.db.management.commands.seed_profile_pictures.S3Storage", return_value=self.storage()),
            mock.patch.object(pictures, "download_portrait", return_value=None),
        ):
            out = run("seed_profile_pictures")
        assert "drawn" in out and "1 kept" in out
        create_user.refresh_from_db()
        assert create_user.avatar_asset_id is not None
        uploader.refresh_from_db()
        assert uploader.avatar_asset_id is None
        # --all replaces even uploaded pictures; generated ones are recognised and replaced
        with (
            mock.patch("plane.db.management.commands.seed_profile_pictures.S3Storage", return_value=self.storage()),
            mock.patch.object(pictures, "download_portrait", return_value=b"\xff\xd8jpeg"),
        ):
            out = run("seed_profile_pictures", all=True)
        assert "photos" in out
        uploader.refresh_from_db()
        assert uploader.avatar_asset_id is not None

    @pytest.mark.django_db
    def test_storage_refusals_are_reported(self, create_user):
        with (
            mock.patch(
                "plane.db.management.commands.seed_profile_pictures.S3Storage", return_value=self.storage(False)
            ),
            mock.patch.object(pictures, "download_portrait", return_value=None),
        ):
            out = run("seed_profile_pictures")
        assert "Could not upload" in out
        broken = self.storage()
        broken.upload_file.side_effect = OSError("down")
        assert pictures.give_picture(create_user, broken) is None
        assert not FileAsset.objects.filter(user=create_user).exists()

    def test_portrait_downloads_only_from_the_image_host(self):
        reply = mock.MagicMock(status=200)
        reply.headers.get_content_type.return_value = "image/jpeg"
        reply.read.return_value = b"jpeg"
        reply.__enter__ = lambda self: self
        reply.__exit__ = lambda self, *args: None
        with mock.patch.object(pictures.urllib.request, "urlopen", return_value=reply) as opened:
            assert pictures.download_portrait("photo-1") == b"jpeg"
        assert opened.call_args.args[0].startswith("https://images.unsplash.com/")
        reply.headers.get_content_type.return_value = "text/html"
        with mock.patch.object(pictures.urllib.request, "urlopen", return_value=reply):
            assert pictures.download_portrait("photo-1") is None
        with mock.patch.object(pictures.urllib.request, "urlopen", side_effect=OSError):
            assert pictures.download_portrait("photo-1") is None
        with mock.patch.object(pictures, "PORTRAIT_URL", "file:///etc/{id}"):
            assert pictures.download_portrait("passwd") is None

    def test_portraits_are_spread_out(self):
        picker = pictures.PortraitPicker()
        people = [mock.MagicMock(first_name=name, display_name="") for name in ("hana", "abel", "", "kidus")]
        picked = [picker.pick(person) for person in people]
        assert all(picked)
        assert pictures.guess_group(mock.MagicMock(first_name="", display_name="")) == "male"
