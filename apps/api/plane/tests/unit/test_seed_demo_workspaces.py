"""Tests for `manage.py seed_demo_workspaces`."""

import uuid
from collections import Counter
from decimal import Decimal
from io import StringIO
from unittest import mock

import pytest
from django.apps import apps
from django.core.management import CommandError, call_command
from django.utils import timezone

from plane.db.management.commands import _demo_workspaces_data as data
from plane.db.management.commands.seed_demo_workspaces import Command
from plane.bgtasks.kpi_framework_task import run_kpi_calculation
from plane.db.models import (
    AwardImage,
    Cycle,
    GlobalTeam,
    KPICalculationRun,
    KPIMemberRating,
    KPIScoreSnapshot,
    Issue,
    Project,
    ProjectMember,
    ProjectTeam,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin
from plane.utils.kpi_framework.awards import employee_of_the_month

SEEDED_APPS = ("db", "license")
# a test value meeting the password policy; never a real password
TEST_PASSWORD = "Demo-Seed-Passw0rd!"
ALL_PEOPLE = data.EAGLELION["people"] + data.STAR_PAY["people"]


def row_counts():
    return {
        model._meta.label: model._default_manager.count()
        for app_label in SEEDED_APPS
        for model in apps.get_app_config(app_label).get_models()
    }


@pytest.fixture
def owner(db):
    instance = Instance.objects.create(
        instance_name="Test",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    user = User.objects.create(email=data.OWNER_EMAIL, username=uuid.uuid4().hex, first_name="Kidus")
    InstanceAdmin.objects.create(instance=instance, user=user, role=20, is_verified=True)
    return user


@pytest.fixture
def passwords(monkeypatch):
    for first_name, last_name, *_ in ALL_PEOPLE:
        monkeypatch.setenv(data.password_setting(data.email(first_name, last_name)), TEST_PASSWORD)


@pytest.fixture(autouse=True)
def outside_world():
    """No internet, object storage or background worker in tests: photos are fake, uploads succeed, and the KPI
    calculation the API queues runs straight away."""
    uploaded = mock.Mock(status_code=204)
    photo = mock.Mock(status_code=200, headers={"Content-Type": "image/jpeg"}, content=b"\xff\xd8jpeg")
    with (
        mock.patch("plane.db.management.commands._demo_performance.download_portrait", return_value=b"\xff\xd8jpeg"),
        mock.patch("plane.db.management.commands._demo_performance.requests.get", return_value=photo),
        mock.patch("plane.db.management.commands._demo_performance.requests.post", return_value=uploaded) as post,
        mock.patch(
            "plane.app.views.kpi_framework.workspace.run_kpi_calculation.delay",
            side_effect=lambda run_id, payload: run_kpi_calculation(run_id, payload),
        ),
    ):
        yield post


def run_seed():
    call_command("seed_demo_workspaces", stdout=StringIO())


@pytest.mark.unit
class TestDemoSeedData:
    def test_every_reference_in_the_dataset_resolves(self):
        Command().check_data((data.EAGLELION, data.STAR_PAY))

    def test_a_broken_reference_is_reported(self):
        broken = {**data.STAR_PAY, "projects": [{**data.STAR_PAY_WALLET, "labels": []}]}
        with pytest.raises(CommandError, match="label feature"):
            Command().check_data((data.EAGLELION, broken))

    def test_demo_people_are_fictional(self):
        emails = [data.email(first_name, last_name) for first_name, last_name, *_ in ALL_PEOPLE]
        assert all(email.endswith("@demo.eaglelion.test") for email in emails)
        assert len(set(emails)) == len(emails)

    def test_list_accounts_prints_setting_names_only(self):
        out = StringIO()
        call_command("seed_demo_workspaces", list_accounts=True, stdout=out)
        lines = out.getvalue().split()
        assert len(lines) == len(ALL_PEOPLE)
        assert all(line.startswith("SEED_PASSWORD_") for line in lines)
        assert "SEED_PASSWORD_ABEL_MEKONNEN" in lines


@pytest.mark.unit
@pytest.mark.django_db
class TestSeedDemoWorkspaces:
    def test_needs_the_instance_owner(self, db, passwords):
        before = row_counts()
        with pytest.raises(CommandError, match="Super Admin"):
            run_seed()
        assert row_counts() == before

    def test_a_missing_password_stops_before_any_account_is_made(self, owner):
        with pytest.raises(CommandError, match="seed-demo"):
            run_seed()
        assert not User.objects.filter(email__endswith=f"@{data.DEMO_DOMAIN}").exists()

    def test_seeds_both_workspaces_through_the_api(self, owner, passwords):
        run_seed()

        eaglelion = Workspace.objects.get(slug=data.EAGLELION["slug"])
        star_pay = Workspace.objects.get(slug=data.STAR_PAY["slug"])
        assert eaglelion.owner == owner and star_pay.owner == owner
        assert set(Project.objects.filter(workspace=eaglelion).values_list("identifier", flat=True)) == {
            "CBESA",
            "CBECN",
            "TLTV",
        }
        assert list(Project.objects.filter(workspace=star_pay).values_list("identifier", flat=True)) == ["SPW"]

        # accounts: hashed temporary passwords to be changed at first sign-in, never plain text
        for first_name, last_name, *_ in ALL_PEOPLE:
            user = User.objects.get(email=data.email(first_name, last_name))
            assert user.is_password_change_required
            assert user.password != TEST_PASSWORD and user.check_password(TEST_PASSWORD)

        # least privilege: only the intended people are workspace admins
        admins = set(
            WorkspaceMember.objects.filter(workspace=eaglelion, role=20).values_list("member__email", flat=True)
        )
        elevated = ("admin", "ceo", "director")
        intended = {data.email(first, last) for first, last, _t, _d, role in data.EAGLELION_PEOPLE if role in elevated}
        assert admins == intended | {data.OWNER_EMAIL}

        # directors direct one department each and are no project's participants
        for person_key, department in data.DIRECTS.items():
            team = GlobalTeam.objects.get(workspace=eaglelion, name=department)
            assert team.director.first_name.lower() == person_key
        assert not ProjectMember.objects.filter(
            project__workspace=eaglelion, member__first_name="Dawit", director_access=False
        ).exists()

        # every enabled teamspace has a lead
        assert not ProjectTeam.objects.filter(project__workspace=eaglelion, lead__isnull=True).exists()

        # Star Pay stays separate and partial: one invited EagleLion person, no custom departments or roles
        star_pay_people = set(
            WorkspaceMember.objects.filter(workspace=star_pay).values_list("member__email", flat=True)
        )
        assert data.email("Rediet", "Mulugeta") in star_pay_people
        assert data.email("Abel", "Mekonnen") not in star_pay_people
        assert not GlobalTeam.objects.filter(workspace=star_pay, name="Quality Assurance").exists()

    def test_project_maturity(self, owner, passwords):
        run_seed()

        def done_share(identifier):
            groups = Counter(
                Issue.issue_objects.filter(project__identifier=identifier).values_list("state__group", flat=True)
            )
            return groups["completed"] / sum(groups.values())

        assert done_share("CBESA") > done_share("CBECN") > done_share("TLTV") == 0
        # finished sprints are in the past, and the running ones include today
        now = timezone.now()
        assert Cycle.objects.filter(project__identifier="CBESA", end_date__lt=now).count() == 4
        assert Cycle.objects.filter(project__identifier="CBESA", start_date__lte=now, end_date__gte=now).count() == 1
        assert not Cycle.objects.filter(project__identifier="TLTV", end_date__lt=now).exists()

    def test_running_again_changes_nothing(self, owner, passwords):
        run_seed()
        before = row_counts()

        run_seed()

        assert row_counts() == before

    def test_profile_pictures_and_spotlight(self, owner, passwords, outside_world):
        run_seed()

        for first_name, last_name, *_ in ALL_PEOPLE:
            user = User.objects.get(email=data.email(first_name, last_name))
            assert user.avatar_asset and user.avatar_asset.is_uploaded
        # the owner is a real person: their picture is theirs to choose
        assert User.objects.get(email=data.OWNER_EMAIL).avatar_asset is None
        for slug in (data.EAGLELION["slug"], data.STAR_PAY["slug"]):
            assert AwardImage.objects.filter(workspace__slug=slug, is_active=True).count() == len(data.AWARDS)
        # every file went to object storage through the presigned upload the API handed out
        assert outside_world.call_count == len(ALL_PEOPLE) + 2 * len(data.AWARDS)

        # only the workspace's own departments remain, so the carousel shows real teams
        eaglelion = Workspace.objects.get(slug=data.EAGLELION["slug"])
        assert set(GlobalTeam.objects.filter(workspace=eaglelion).values_list("name", flat=True)) == {
            name for name, *_ in data.DEPARTMENTS
        }
        assert WorkspaceMember.objects.get(workspace=eaglelion, member=owner).role == 20
        assert GlobalTeam.objects.get(workspace=eaglelion, name="Product Management").is_default

    def test_kpi_scores_come_from_the_engine(self, owner, passwords):
        run_seed()
        eaglelion = Workspace.objects.get(slug=data.EAGLELION["slug"])

        # leads rated their members and directors rated their leads, dated in the month they cover
        assert KPIMemberRating.objects.filter(workspace=eaglelion, rater__first_name="Dawit").exists()
        assert not KPIMemberRating.objects.filter(rater=owner).exists()

        # a successful calculation for every month with seeded work, and nothing double counted
        runs = KPICalculationRun.objects.filter(workspace=eaglelion, status="succeeded")
        assert runs.values("period_start").distinct().count() == runs.count() >= 2
        for snapshot in KPIScoreSnapshot.objects.filter(workspace=eaglelion):
            weighted = sum(Decimal(dimension["weighted_score"]) for dimension in snapshot.dimensions)
            assert abs(weighted - snapshot.overall_score) <= Decimal("0.05")
            assert snapshot.member.member_workspace.get(workspace=eaglelion).role == 15

        # last month has an Employee of the Month in every department, from the stored scores
        period, provisional, winners = employee_of_the_month(eaglelion.id, timezone.localdate())
        assert not provisional
        assert all(entry["winner"] is not None for entry in winners)
        assert {entry["global_team"].name for entry in winners} == {name for name, *_ in data.DEPARTMENTS}

    def test_no_media_skips_pictures_only(self, owner, passwords, outside_world):
        call_command("seed_demo_workspaces", no_media=True, stdout=StringIO())

        assert outside_world.call_count == 0
        assert not User.objects.filter(email__endswith=f"@{data.DEMO_DOMAIN}", avatar_asset__isnull=False).exists()
        assert KPICalculationRun.objects.filter(status="succeeded").exists()
