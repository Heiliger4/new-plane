"""The demo-data generator: `manage.py create_dummy_data` and the Celery task behind it."""

from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command

from plane.db.models import Issue, Project, Workspace, WorkspaceMember


def run(name, *args, inputs=None, **options):
    out, err = StringIO(), StringIO()
    with mock.patch("builtins.input", side_effect=list(inputs or [])):
        call_command(name, *args, stdout=out, stderr=err, **options)
    return out.getvalue() + err.getvalue()


@pytest.mark.unit
class TestDummyData:
    @pytest.mark.django_db
    def test_demo_data_generator(self, create_user):
        from seed.tasks.dummy_data import create_dummy_data

        workspace = Workspace.objects.create(name="Demo", slug="demo-ws", owner=create_user)
        WorkspaceMember.objects.create(workspace=workspace, member=create_user, role=20)
        create_dummy_data(
            slug="demo-ws",
            email=create_user.email,
            members=[],
            issue_count=6,
            cycle_count=2,
            module_count=2,
            pages_count=2,
            intake_issue_count=2,
        )
        project = Project.objects.get(workspace=workspace)
        assert Issue.all_objects.filter(project=project).count() >= 6

    @pytest.mark.django_db
    def test_demo_data_command(self, create_user):
        with mock.patch("seed.tasks.dummy_data.create_dummy_data") as make:
            out = run(
                "create_dummy_data",
                inputs=["Demo", "demo-cmd", create_user.email, "", "1", "3", "1", "1", "1", "1"],
            )
        assert "pushed" in out
        make.assert_called_once()
        assert Workspace.objects.filter(slug="demo-cmd").exists()
        assert "already exists" in run("create_dummy_data", inputs=["Demo", "demo-cmd"])
        assert "required" in run("create_dummy_data", inputs=["Demo", ""])
