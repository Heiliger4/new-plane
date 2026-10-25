"""History helpers ignore ids that aren't ids instead of querying with them."""

import pytest

from plane.bgtasks.issue_activities_task import (
    extract_ids,
    track_assignees,
    track_labels,
    track_parent,
    track_state,
)
from plane.db.models import Issue, Project, State


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Inputs", identifier="INP", workspace=workspace, created_by=create_user)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    issue = Issue.objects.create(name="Work", project=project, state=todo)
    return {"project": project, "todo": todo, "issue": issue, "actor": create_user, "workspace": workspace}


def track(helper, setup, requested, current):
    activities = []
    helper(
        requested,
        current,
        str(setup["issue"].id),
        str(setup["project"].id),
        str(setup["workspace"].id),
        str(setup["actor"].id),
        activities,
        1,
    )
    return activities


@pytest.mark.unit
class TestHistoryInputs:
    def test_extract_ids(self):
        assert extract_ids(None, "label_ids", "labels") == set()
        assert extract_ids({"label_ids": [1]}, "label_ids", "labels") == {"1"}
        assert extract_ids({"labels": [2]}, "label_ids", "labels") == {"2"}

    @pytest.mark.django_db
    def test_a_parent_that_isnt_an_id_is_ignored(self, setup):
        assert track(track_parent, setup, {"parent": "nope"}, {"parent": None}) == []
        assert track(track_parent, setup, {"parent": None}, {"parent": "nope"}) == []

    @pytest.mark.django_db
    def test_a_state_that_isnt_an_id_counts_as_none(self, setup):
        state = str(setup["todo"].id)
        assert track(track_state, setup, {"state": "nope"}, {"state": "also-nope"}) == []
        changed = track(track_state, setup, {"state": state}, {"state": "nope"})
        assert len(changed) == 1 and changed[0].new_identifier == setup["todo"].id

    @pytest.mark.django_db
    def test_labels_and_assignees_that_arent_ids_are_skipped(self, setup):
        assert track(track_labels, setup, {"label_ids": ["nope"]}, {"label_ids": []}) == []
        assert track(track_labels, setup, {"label_ids": []}, {"label_ids": ["nope"]}) == []
        assert track(track_assignees, setup, {"assignee_ids": ["nope"]}, {"assignee_ids": []}) == []
        dropped = track(
            track_assignees, setup, {"assignee_ids": []}, {"assignee_ids": ["nope", str(setup["actor"].id)]}
        )
        assert [activity.old_identifier for activity in dropped] == [setup["actor"].id]
