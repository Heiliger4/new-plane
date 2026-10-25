"""Version history jobs: work item versions, description versions, and the page mention log."""

import uuid
from unittest import mock

import pytest

from plane.bgtasks.issue_description_version_sync import sync_issue_description_version
from plane.bgtasks.issue_version_sync import get_owner_id, sync_issue_version
from plane.bgtasks.page_transaction_task import extract_all_components, get_entity_details, page_transaction
from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueDescriptionVersion,
    IssueLabel,
    IssueVersion,
    Label,
    Module,
    ModuleIssue,
    Page,
    PageLog,
    Project,
    ProjectMember,
    State,
)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Hist", identifier="HIS", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    return project, state


def item(project, name="Item", **extra):
    project, state = project
    return Issue.objects.create(name=name, project=project, state=state, **extra)


@pytest.mark.unit
class TestWorkItemVersions:
    @pytest.mark.django_db
    def test_backfill_records_each_work_item_with_its_links(self, project, create_user):
        first = item(project, "First", created_by=create_user)
        item(project, "Second", created_by=create_user)
        proj, _ = project
        label = Label.objects.create(name="tag", project=proj, workspace=proj.workspace)
        IssueLabel.objects.create(issue=first, label=label, project=proj)
        IssueAssignee.objects.create(issue=first, assignee=create_user, project=proj)
        cycle = Cycle.objects.create(name="S", project=proj, owned_by=create_user)
        CycleIssue.objects.create(cycle=cycle, issue=first, project=proj)
        module = Module.objects.create(name="M", project=proj)
        ModuleIssue.objects.create(module=module, issue=first, project=proj)
        IssueVersion.objects.all().delete()

        with mock.patch("plane.bgtasks.issue_version_sync.sync_issue_version.apply_async") as next_batch:
            sync_issue_version(batch_size=1)
            next_batch.assert_called_once()
            assert next_batch.call_args.kwargs["kwargs"]["offset"] == 1
            sync_issue_version(batch_size=1, offset=1)
        version = IssueVersion.objects.get(issue=first)
        assert list(map(str, version.labels)) == [str(label.id)]
        assert list(map(str, version.assignees)) == [str(create_user.id)]
        assert version.cycle == cycle.id and list(map(str, version.modules)) == [str(module.id)]
        assert IssueVersion.objects.count() == 2

    @pytest.mark.django_db
    def test_owner_falls_back_to_the_project_admin(self, project, create_user):
        orphan = item(project)
        Issue.objects.filter(pk=orphan.pk).update(created_by=None, updated_by=None)
        assert get_owner_id(Issue.objects.get(pk=orphan.pk)) == create_user.id

    @pytest.mark.django_db
    def test_nothing_to_do_without_work_items(self, db):
        Issue.objects.all().delete()
        sync_issue_version()
        assert IssueVersion.objects.count() == 0


@pytest.mark.unit
class TestDescriptionVersions:
    @pytest.mark.django_db
    def test_backfill(self, project, create_user):
        item(project, "Doc", created_by=create_user, description_html="<p>Hello</p>")
        IssueDescriptionVersion.objects.all().delete()
        sync_issue_description_version()
        version = IssueDescriptionVersion.objects.get()
        assert version.description_html == "<p>Hello</p>" and version.owned_by_id == create_user.id


@pytest.mark.unit
class TestPageMentionLog:
    def test_components_are_extracted(self):
        html = (
            '<mention-component id="m1" entity_identifier="u1" entity_name="user_mention"></mention-component>'
            '<image-component id="i1" src="asset-1"></image-component>'
        )
        found = extract_all_components(html)
        assert found["mention-component"][0]["entity_identifier"] == "u1"
        assert get_entity_details("image-component", found["image-component"][0])["entity_identifier"] == "asset-1"
        assert set(get_entity_details("unknown", {}).values()) == {None}
        assert extract_all_components("") == {"mention-component": [], "image-component": []}

    @pytest.mark.django_db
    def test_added_and_removed_mentions(self, workspace, create_user):
        page = Page.objects.create(name="P", workspace=workspace, owned_by=create_user)
        other = Page.objects.create(name="Other", workspace=workspace, owned_by=create_user)
        mention_id = str(uuid.uuid4())
        PageLog.objects.create(transaction=mention_id, page=other, workspace=workspace, entity_name="user_mention")
        mention = (
            f'<mention-component id="{mention_id}" entity_identifier="{create_user.id}" '
            'entity_name="user_mention"></mention-component>'
        )
        page_transaction(mention, None, page.id)
        assert PageLog.objects.filter(page=page, transaction=mention_id).exists()
        page_transaction("<p></p>", mention, page.id)
        assert not PageLog.objects.filter(page=page, transaction=mention_id).exists()
        # another page's log entry with the same editor id is left alone
        assert PageLog.objects.filter(page=other, transaction=mention_id).exists()

    @pytest.mark.django_db
    def test_unknown_page_is_ignored(self, db):
        page_transaction("<p></p>", None, "00000000-0000-0000-0000-000000000000")


@pytest.mark.unit
class TestDescriptionVersionJob:
    """Edits by the same person within ten minutes update one version; anything else starts a new one."""

    @pytest.mark.django_db
    def test_versions_follow_edits(self, workspace, create_user):
        import json
        from datetime import timedelta
        from uuid import uuid4

        from django.utils import timezone

        from plane.bgtasks.issue_description_version_task import issue_description_version_task
        from plane.db.models import Issue, IssueDescriptionVersion, Project, State, User

        project = Project.objects.create(name="V", identifier="VER", workspace=workspace)
        state = State.objects.create(name="T", project=project, workspace=workspace, group="started")
        issue = Issue.objects.create(name="I", project=project, state=state, description_html="<p>one</p>")
        versions = IssueDescriptionVersion.objects.filter(issue=issue)

        issue_description_version_task("{}", issue.id, create_user.id, is_creating=True)
        assert versions.count() == 1
        # nothing changed: nothing recorded
        issue_description_version_task(json.dumps({"description_html": "<p>one</p>"}), issue.id, create_user.id)
        assert versions.count() == 1
        # the same person again, soon after: the version is updated
        Issue.objects.filter(pk=issue.pk).update(description_html="<p>two</p>")
        issue_description_version_task(json.dumps({"description_html": "<p>one</p>"}), issue.id, create_user.id)
        assert versions.count() == 1 and versions.first().description_html == "<p>two</p>"
        # someone else: a new version
        other = User.objects.create(email="v2@eaglelionsystems.com", username="v2_user")
        Issue.objects.filter(pk=issue.pk).update(description_html="<p>three</p>")
        issue_description_version_task(json.dumps({"description_html": "<p>two</p>"}), issue.id, other.id)
        assert versions.count() == 2
        # the same person much later: a new version too
        versions.update(last_saved_at=timezone.now() - timedelta(hours=1))
        Issue.objects.filter(pk=issue.pk).update(description_html="<p>four</p>")
        issue_description_version_task(json.dumps({"description_html": "<p>three</p>"}), issue.id, other.id)
        assert versions.count() == 3
        # a deleted work item or broken input is skipped
        assert issue_description_version_task("{}", uuid4(), create_user.id) is None
        assert issue_description_version_task("{not json", issue.id, create_user.id) is None
        assert versions.count() == 3
