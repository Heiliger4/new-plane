"""`manage.py seed_activity_log` against a workspace that already has real activity log entries."""

import pytest

from plane.db.models import Project, ProjectMember, WorkspaceActivityLog


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.mark.contract
class TestSampleData:
    @pytest.mark.django_db
    def test_sample_entries_are_added_and_removed_without_touching_real_ones(self, workspace, project, create_user):
        from django.core.management import call_command

        real = WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=create_user,
            action="create",
            resource_type="project",
            method="POST",
            path="/x",
            status_code=201,
        )
        call_command("seed_activity_log", workspace=workspace.slug, days=5)
        samples = WorkspaceActivityLog.objects.filter(workspace=workspace).exclude(pk=real.pk)
        assert samples.count() > 10
        call_command("seed_activity_log", workspace=workspace.slug, clear=True)
        assert list(WorkspaceActivityLog.objects.filter(workspace=workspace).values_list("pk", flat=True)) == [real.pk]
