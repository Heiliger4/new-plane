"""Model basics: every stored object prints (logs and admin screens use it), soft-deleted workspaces free their slug."""

import pytest
from django.apps import apps

from plane.db.models import FileAsset, IssueDescriptionVersion, Issue, Workspace


def workspace_seed(workspace_id):
    """A starter project to have objects to look at; it comes from the seed app (seed/), skipped without it."""
    pytest.importorskip("seed.tasks.workspace_seed").workspace_seed(workspace_id)


@pytest.mark.unit
class TestModelBasics:
    @pytest.mark.django_db
    def test_every_object_prints(self, workspace, create_user):
        workspace_seed(workspace.id)  # a starter project: states, labels, sprints, modules, work items, pages, views
        printed = 0
        for model in apps.get_app_config("db").get_models():
            manager = getattr(model, "all_objects", model._default_manager)
            for obj in manager.all()[:3]:
                assert isinstance(str(obj), str), model.__name__
                printed += 1
        assert printed > 50

    @pytest.mark.django_db
    def test_soft_deleting_a_workspace_frees_its_slug(self, create_user):
        ws = Workspace.objects.create(name="Old", slug="old-team", owner=create_user)
        ws.delete()
        gone = Workspace.all_objects.get(pk=ws.pk)
        assert gone.deleted_at is not None and gone.slug.startswith("old-team__")
        # the slug can be used again
        assert Workspace.objects.create(name="New", slug="old-team", owner=create_user).slug == "old-team"

    @pytest.mark.django_db
    def test_workspace_logo_link(self, create_user):
        ws = Workspace.objects.create(name="Logo", slug="logo-ws", owner=create_user)
        assert ws.logo_url is None
        ws.logo = "https://example.com/logo.png"
        assert ws.logo_url == "https://example.com/logo.png"
        ws.logo_asset = FileAsset.objects.create(
            attributes={"name": "logo.png"}, asset="logo.png", workspace=ws, entity_type="WORKSPACE_LOGO"
        )
        assert ws.logo_url == ws.logo_asset.asset_url

    @pytest.mark.django_db
    def test_description_versions_are_logged(self, workspace, create_user):
        workspace_seed(workspace.id)
        issue = Issue.objects.filter(workspace=workspace).first()
        assert IssueDescriptionVersion.log_issue_description_version(issue, create_user.id) is True
        assert IssueDescriptionVersion.objects.filter(issue=issue).exists()
        assert IssueDescriptionVersion.log_issue_description_version(issue, None) is False
