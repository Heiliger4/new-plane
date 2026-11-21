"""seed_attention: projects that put every kind of item on the dashboard's "Needs your attention" list."""

from io import StringIO
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from plane.db.models import Issue, Project, User, WorkspaceMember
from plane.utils import executive_dashboard

from seed.lib.cleanup import Cleanup
from seed.management.commands.seed_attention import PROJECTS, SOURCE


def run(*args, **options):
    out = StringIO()
    call_command("seed_attention", *args, stdout=out, stderr=out, **options)
    return out.getvalue()


@pytest.fixture
def members(db, workspace, create_user):
    people = [create_user]
    for name in ("abebe", "sara", "hana", "liya", "tom", "yonas", "nofit"):
        user = User.objects.create(email=f"{name}-{uuid4().hex[:6]}@example.com", username=f"{name}_{uuid4().hex[:6]}")
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        people.append(user)
    return people


@pytest.mark.unit
class TestSeedAttention:
    @pytest.mark.django_db
    def test_every_kind_of_attention_item_is_there_for_every_member(self, workspace, members):
        run("--workspace", workspace.slug)
        # what the dashboard computes for any member (here the last one, not the owner)
        cards = {card["name"]: card for card in executive_dashboard.project_overview(members[-1], workspace)}
        assert set(cards) == {name for _, name, _ in PROJECTS}
        assert cards["Payments Gateway"]["stats"]["overdue"] == 1
        mobile = cards["Mobile Banking v2"]
        assert mobile["stats"]["overdue"] == 6 and mobile["stats"]["blocked"] == 1
        # behind schedule: 2 of 10 done with about 70% of the sprint's time used
        assert mobile["current_sprint"]["stats"]["completion"] == 20.0
        loans = cards["Loan Origination"]
        assert loans["stats"]["blocked"] == 3 and loans["current_sprint"]["stats"]["remaining"] == 2
        assert cards["Branch Kiosk"]["status"] == "not_started" and cards["Data Warehouse"]["status"] == "not_started"
        assert not Issue.objects.filter(project__external_source=SOURCE).exclude(external_source=SOURCE).exists()

    @pytest.mark.django_db
    def test_two_people_carry_far_more_than_the_rest(self, workspace, members):
        run("--workspace", workspace.slug)
        loads = sorted(
            (person["stats"]["remaining"] for person in executive_dashboard.people_overview(members[0], workspace)),
            reverse=True,
        )
        average = sum(load for load in loads if load) / len([load for load in loads if load])
        assert loads[0] > average * 1.5 and loads[1] > average * 1.5

    @pytest.mark.django_db
    def test_running_again_replaces_and_clear_removes(self, workspace, members):
        run("--workspace", workspace.slug)
        run("--workspace", workspace.slug)
        assert Project.objects.filter(workspace=workspace, external_source=SOURCE).count() == len(PROJECTS)
        assert "Removed 5" in run("--workspace", workspace.slug, "--clear")
        assert not Project._base_manager.filter(external_source=SOURCE).exists()

    @pytest.mark.django_db
    def test_the_cleanup_removes_it_too(self, workspace, members):
        run("--workspace", workspace.slug)
        Cleanup(only=["scenarios"]).run(dry_run=False)
        assert not Project._base_manager.filter(external_source=SOURCE).exists()

    @pytest.mark.django_db
    def test_refusals(self, workspace, create_user):
        with pytest.raises(CommandError, match="No workspace"):
            run("--workspace", "nowhere")
        with pytest.raises(CommandError, match="at least 6 members"):
            run("--workspace", workspace.slug)
