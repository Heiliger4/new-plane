"""The project scenario seed adds sample work of every kind and removes only what it added."""

from unittest import mock

import pytest
from django.core.management import call_command

from plane.db.models import (
    Cycle,
    Intake,
    IntakeIssue,
    Issue,
    IssueRelation,
    Label,
    Module,
    Page,
    Project,
    ProjectMember,
    State,
)


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.db.mixins.soft_delete_related_objects.delay"):
        yield


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="CBE Test", identifier="CBET", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    for index, (name, group) in enumerate(
        [("Backlog", "backlog"), ("Todo", "unstarted"), ("In Progress", "started"), ("Done", "completed"),
         ("Cancelled", "cancelled"), ("Triage", "triage")]
    ):  # fmt: skip
        State.objects.create(name=name, group=group, project=project, sequence=index, default=group == "unstarted")
    Label.objects.create(name="bug", project=project)
    Label.objects.create(name="security", project=project)
    Intake.objects.create(name="Intake", project=project, is_default=True)
    return project


@pytest.mark.contract
class TestSeedProjectScenarios:
    @pytest.mark.django_db
    def test_every_scenario_is_added_and_cleared_without_touching_real_work(self, workspace, project):
        real = Issue.objects.create(project=project, name="Real work")
        call_command("seed_project_scenarios", project="CBET", workspace=workspace.slug)

        samples = Issue.all_objects.filter(project=project, external_source="eaglelion_scenarios")
        assert samples.count() > 60
        groups = set(samples.values_list("state__group", flat=True))
        assert {"backlog", "unstarted", "started", "completed", "cancelled", "triage"} <= groups
        assert set(samples.values_list("priority", flat=True)) == {"urgent", "high", "medium", "low", "none"}
        assert samples.filter(parent__parent__isnull=False).exists()  # two levels of sub-items
        assert samples.filter(archived_at__isnull=False).exists()
        assert set(IntakeIssue.objects.filter(project=project).values_list("status", flat=True)) == {-2, -1, 0, 1, 2}
        assert IssueRelation.objects.filter(project=project).values("relation_type").distinct().count() >= 5
        assert set(Module.objects.filter(project=project).values_list("status", flat=True)) >= {
            "backlog", "planned", "in-progress", "paused", "completed", "cancelled"
        }  # fmt: skip
        assert Cycle.objects.filter(project=project, start_date__isnull=True).exists()
        assert Page.objects.filter(project_pages__project=project, parent__isnull=False).exists()

        call_command("seed_project_scenarios", project="CBET", workspace=workspace.slug, clear=True)
        assert list(Issue.all_objects.filter(project=project).values_list("pk", flat=True)) == [real.pk]
        assert not Cycle.all_objects.filter(project=project).exists()
        assert not Page.all_objects.filter(project_pages__project=project).exists()
