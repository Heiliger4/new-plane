"""`manage.py seed_deadlines`: sample cases for a demonstration, added and removed without touching real ones."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.utils import timezone

from plane.db.models import (
    DelayCase,
    Issue,
    IssueAssignee,
    Notification,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    WorkItemDeadline,
    WorkspaceDeadlineSetting,
    WorkspaceMember,
)


def person(workspace, prefix):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.test", username=f"{prefix}_{uid}", first_name=prefix)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def org(workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    people = {key: person(workspace, key) for key in ("dev", "dev2", "lead", "director", "cto")}
    team = ProjectTeam.objects.create(project=project, name="Backend")
    team.leads.set([people["lead"]])
    team.directors.set([people["director"]])
    project.ctos.set([people["cto"]])
    state = State.objects.create(name="Todo", project=project, group="unstarted", default=True)
    for key in ("dev", "dev2", "lead"):
        ProjectMember.objects.create(project=project, member=people[key], role=15)
        ProjectTeamMember.objects.create(team=team, member=people[key], project=project, workspace=workspace)
    for index in range(8):
        for key in ("dev", "dev2"):
            issue = Issue.objects.create(
                name=f"{key} task {index}",
                project=project,
                workspace=workspace,
                state=state,
                target_date=timezone.localdate() - timedelta(days=index + 1),
            )
            IssueAssignee.objects.create(issue=issue, assignee=people[key], project=project, workspace=workspace)
    return {"project": project, **people}


@pytest.mark.contract
class TestSampleDeadlines:
    @pytest.mark.django_db
    def test_samples_are_added_quietly_and_removed_without_touching_real_cases(self, workspace, org):
        from plane.utils.deadlines import cases

        real_issue = Issue.objects.filter(project=org["project"]).first()
        with mock.patch("plane.utils.deadlines.notify.case_event"):
            real, _ = cases.open_case(real_issue, org["dev"], real_issue.target_date - timedelta(days=30))
        targets = {issue.pk: issue.target_date for issue in Issue.objects.all()}

        with mock.patch("plane.db.mixins.soft_delete_related_objects.delay"):
            call_command("seed_deadlines", workspace=workspace.slug)
        samples = DelayCase.objects.filter(workspace=workspace).exclude(pk=real.pk)
        statuses = set(samples.values_list("status", flat=True))
        assert samples.count() >= 10
        assert {"awaiting_justification", "pending_lead", "pending_director", "approved", "rejected"} <= statuses
        assert WorkItemDeadline.objects.filter(workspace=workspace, status="pending").count() == 3
        # nobody was told, the work items are untouched, and deadline approvals are on from now
        assert not Notification.objects.filter(sender="deadline").exists()
        assert {issue.pk: issue.target_date for issue in Issue.objects.all()} == targets
        assert WorkspaceDeadlineSetting.objects.get(workspace=workspace).enabled

        # running it again adds nothing twice
        call_command("seed_deadlines", workspace=workspace.slug)
        assert DelayCase.objects.filter(workspace=workspace).exclude(pk=real.pk).count() == samples.count()

        call_command("seed_deadlines", workspace=workspace.slug, clear=True)
        assert list(DelayCase.objects.filter(workspace=workspace).values_list("pk", flat=True)) == [real.pk]
        assert not WorkItemDeadline.objects.filter(workspace=workspace).exists()
