"""Work item input checks: nothing from another project gets in (state, parent, labels, assignees, estimate)."""

import pytest

from plane.app.serializers import IssueCreateSerializer
from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


@pytest.fixture
def two_projects(db, workspace, create_user):
    def make(name, identifier):
        project = Project.objects.create(name=name, identifier=identifier, workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
        state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
        label = Label.objects.create(name="bug", project=project, workspace=workspace)
        issue = Issue.objects.create(name=f"{name} item", project=project, state=state)
        estimate = Estimate.objects.create(name="Points", project=project, workspace=workspace)
        point = EstimatePoint.objects.create(estimate=estimate, key=1, value="1", project=project, workspace=workspace)
        return {"project": project, "state": state, "label": label, "issue": issue, "point": point}

    return make("Mine", "MIN"), make("Theirs", "THR")


def serializer(project, data, instance=None, **context):
    return IssueCreateSerializer(
        instance,
        data=data,
        partial=instance is not None,
        context={
            "project_id": project.id,
            "workspace_id": project.workspace_id,
            "default_assignee_id": None,
            **context,
        },
    )


@pytest.mark.unit
class TestWorkItemValidation:
    @pytest.mark.django_db
    def test_a_clean_work_item_is_created_with_its_links(self, two_projects, create_user):
        mine, _ = two_projects
        s = serializer(
            mine["project"],
            {
                "name": "Clean",
                "state_id": str(mine["state"].id),
                "parent_id": str(mine["issue"].id),
                "label_ids": [str(mine["label"].id)],
                "assignee_ids": [str(create_user.id)],
            },
        )
        assert s.is_valid(), s.errors
        issue = s.save()
        assert issue.parent_id == mine["issue"].id
        assert IssueLabel.objects.filter(issue=issue, label=mine["label"]).exists()
        assert IssueAssignee.objects.filter(issue=issue, assignee=create_user).exists()

    @pytest.mark.django_db
    @pytest.mark.parametrize("field", ["state_id", "parent_id", "estimate_point"])
    def test_references_to_another_project_are_refused(self, two_projects, field):
        mine, theirs = two_projects
        value = {"state_id": theirs["state"].id, "parent_id": theirs["issue"].id, "estimate_point": theirs["point"].id}
        s = serializer(mine["project"], {"name": "x", field: str(value[field])})
        assert not s.is_valid()

    @pytest.mark.django_db
    def test_labels_and_assignees_from_elsewhere_are_dropped(self, two_projects, workspace):
        mine, theirs = two_projects
        stranger = User.objects.create(email="s@elsewhere.test", username="s_elsewhere")
        guest = User.objects.create(email="g@ws.test", username="g_ws")
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        ProjectMember.objects.create(project=mine["project"], member=guest, role=5, is_active=True)
        s = serializer(
            mine["project"],
            {"name": "x", "label_ids": [str(theirs["label"].id)], "assignee_ids": [str(stranger.id), str(guest.id)]},
        )
        assert s.is_valid(), s.errors
        issue = s.save()
        assert not IssueLabel.objects.filter(issue=issue).exists()
        assert not IssueAssignee.objects.filter(issue=issue).exists()  # guests and outsiders can't be assigned

    @pytest.mark.django_db
    def test_dates_and_content_are_checked(self, two_projects):
        mine, _ = two_projects
        backwards = serializer(mine["project"], {"name": "x", "start_date": "2026-05-02", "target_date": "2026-05-01"})
        assert not backwards.is_valid()
        cleaned = serializer(mine["project"], {"name": "x", "description_html": "<p>ok</p><script>alert(1)</script>"})
        assert cleaned.is_valid(), cleaned.errors
        assert "<script" not in cleaned.validated_data["description_html"]
        assert "<p>ok</p>" in cleaned.validated_data["description_html"]

    @pytest.mark.django_db
    def test_updating_labels_and_assignees_replaces_them(self, two_projects, create_user):
        mine, _ = two_projects
        other_label = Label.objects.create(name="ui", project=mine["project"], workspace=mine["project"].workspace)
        issue = serializer(mine["project"], {"name": "x", "label_ids": [str(mine["label"].id)]})
        assert issue.is_valid()
        issue = issue.save()
        update = serializer(
            mine["project"],
            {"label_ids": [str(other_label.id)], "assignee_ids": [str(create_user.id)]},
            instance=issue,
        )
        assert update.is_valid(), update.errors
        update.save()
        assert list(IssueLabel.objects.filter(issue=issue).values_list("label_id", flat=True)) == [other_label.id]
        assert IssueAssignee.objects.filter(issue=issue, assignee=create_user).exists()
        clear = serializer(mine["project"], {"label_ids": [], "assignee_ids": []}, instance=issue)
        assert clear.is_valid()
        clear.save()
        assert not IssueLabel.objects.filter(issue=issue).exists()
