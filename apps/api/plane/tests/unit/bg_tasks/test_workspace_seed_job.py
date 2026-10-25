"""A new workspace gets its starter project (states, labels, sprints, modules, work items, a view and pages)."""

import pytest

from plane.bgtasks.workspace_seed_task import read_seed_file, workspace_seed
from plane.db.models import Cycle, Issue, IssueView, Label, Module, Page, Project, State, User, WorkspaceMember


@pytest.mark.unit
class TestWorkspaceSeed:
    @pytest.mark.django_db
    def test_a_new_workspace_gets_the_starter_project(self, workspace):
        workspace_seed(workspace.id)

        bot = User.objects.get(username=f"bot_user_{workspace.id}")
        assert bot.is_bot and bot.display_name == "Eaglelion"
        assert WorkspaceMember.objects.get(workspace=workspace, member=bot).role == 20

        project = Project.objects.get(workspace=workspace, created_by=bot)
        assert State.objects.filter(project=project).count() >= len(read_seed_file("states.json"))
        assert Label.objects.filter(project=project).count() == len(read_seed_file("labels.json"))
        assert Cycle.objects.filter(project=project).count() == len(read_seed_file("cycles.json"))
        assert Module.objects.filter(project=project).count() == len(read_seed_file("modules.json"))
        assert Issue.objects.filter(project=project).count() == len(read_seed_file("issues.json"))
        assert IssueView.objects.filter(project=project).count() == len(read_seed_file("views.json"))
        assert Page.objects.filter(workspace=workspace).count() == len(read_seed_file("pages.json"))

    def test_missing_seed_files_read_as_nothing(self):
        assert read_seed_file("does-not-exist.json") is None

    @pytest.mark.django_db
    def test_unknown_workspace_fails_loudly(self):
        with pytest.raises(Exception):
            workspace_seed("00000000-0000-0000-0000-000000000000")


@pytest.mark.unit
class TestStarterContent:
    def test_nothing_loads_from_outside_servers(self):
        import re
        from pathlib import Path

        from django.conf import settings

        outside = re.compile(r"https?://(?!www\.w3\.org/)")  # the SVG namespace is a name, never fetched
        for path in sorted(Path(settings.SEED_DIR, "data").glob("*.json")):
            text = path.read_text()
            assert not outside.search(text), f"{path.name} links to an outside server"
            assert not re.search(r"\bPlane\b", text), f"{path.name} still says Plane"
