"""The JSON `filters` engine: and/or/not trees work, and anything malformed, too deep or not allowed is refused."""

import json
from types import SimpleNamespace

import pytest
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory
from rest_framework.request import Request

from plane.db.models import Issue, Project, State
from plane.utils.filters import ComplexFilterBackend, IssueFilterSet


def request_with(filters=None):
    params = {} if filters is None else {"filters": filters if isinstance(filters, str) else json.dumps(filters)}
    return Request(APIRequestFactory().get("/x", params))


@pytest.fixture
def items(db, workspace, create_user):
    project = Project.objects.create(name="F", identifier="FLT", workspace=workspace)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    done = State.objects.create(name="Done", project=project, workspace=workspace, group="completed")
    made = {
        "urgent_todo": Issue.objects.create(name="urgent todo", project=project, state=todo, priority="urgent"),
        "low_done": Issue.objects.create(name="low done", project=project, state=done, priority="low"),
        "high_todo": Issue.objects.create(name="high todo", project=project, state=todo, priority="high"),
    }
    return SimpleNamespace(queryset=Issue.objects.filter(project=project), todo=todo, done=done, **made)


VIEW = SimpleNamespace(filterset_class=IssueFilterSet)


def names(queryset):
    return sorted(issue.name for issue in queryset)


@pytest.mark.unit
class TestComplexFilters:
    @pytest.mark.django_db
    def test_trees(self, items):
        backend = ComplexFilterBackend()

        def run(filters):
            return names(backend.filter_queryset(request_with(filters), items.queryset, VIEW))

        assert run(None) == ["high todo", "low done", "urgent todo"]
        assert run({}) == ["high todo", "low done", "urgent todo"]
        assert run({"state_group": "completed"}) == ["low done"]
        assert run({"or": [{"priority": "urgent"}, {"state_group": "completed"}]}) == ["low done", "urgent todo"]
        assert run({"and": [{"state_group": "unstarted"}, {"not": {"priority": "urgent"}}]}) == ["high todo"]
        assert run({"state_id__in": f"{items.todo.id},{items.done.id}"}) == ["high todo", "low done", "urgent todo"]
        # filters can also be passed in directly
        direct = backend.filter_queryset(request_with(), items.queryset, VIEW, filter_data={"priority": "low"})
        assert names(direct) == ["low done"]

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "bad",
        [
            "{not json",
            "[1, 2]",
            {"or": []},
            {"and": "x"},
            {"or": ["x"]},
            {"not": ["x"]},
            {"or": [{"priority": "low"}], "and": [{"priority": "low"}]},
            {"or": [{"priority": "low"}], "priority": "low"},
            {"password": "x"},
            {"state_id": "not-a-uuid"},
            {"and": [{"and": [{"and": [{"and": [{"and": [{"and": [{"priority": "low"}]}]}]}]}]}]},
            {"or": [{}]},
            {"priority": []},
            {"priority__in": [{"a": 1}]},
            {"priority": {"a": 1}},
            {"or": [{"priority": "low", "AND": "x"}]},
            {"not": {}},
        ],
    )
    def test_refused(self, items, bad):
        with pytest.raises(ValidationError):
            ComplexFilterBackend().filter_queryset(request_with(bad), items.queryset, VIEW)

    @pytest.mark.django_db
    def test_no_filterset_means_no_filtering(self, items):
        with pytest.raises(ValidationError):
            ComplexFilterBackend().filter_queryset(request_with({"priority": "low"}), items.queryset, SimpleNamespace())

    def test_max_depth_setting(self):
        backend = ComplexFilterBackend()
        assert backend._get_max_depth(SimpleNamespace(complex_filter_max_depth=2)) == 2
        assert backend._get_max_depth(SimpleNamespace(complex_filter_max_depth=0)) == backend.default_max_depth
        assert backend._get_max_depth(SimpleNamespace(complex_filter_max_depth="lots")) == backend.default_max_depth


@pytest.mark.unit
class TestEachFilter:
    @pytest.mark.django_db
    def test_people_labels_sprints_modules_and_archive(self, items, create_user, workspace):
        from django.utils import timezone

        from plane.db.models import (
            Cycle,
            CycleIssue,
            IssueAssignee,
            IssueLabel,
            IssueMention,
            IssueSubscriber,
            Label,
            Module,
            ModuleIssue,
        )

        target = items.urgent_todo
        project = target.project
        label = Label.objects.create(name="bug", project=project, workspace=workspace)
        cycle = Cycle.objects.create(name="S1", project=project, workspace=workspace, owned_by=create_user)
        module = Module.objects.create(name="M1", project=project, workspace=workspace)
        IssueAssignee.objects.create(issue=target, assignee=create_user, project=project, workspace=workspace)
        IssueLabel.objects.create(issue=target, label=label, project=project, workspace=workspace)
        CycleIssue.objects.create(issue=target, cycle=cycle, project=project, workspace=workspace)
        ModuleIssue.objects.create(issue=target, module=module, project=project, workspace=workspace)
        IssueMention.objects.create(issue=target, mention=create_user, project=project, workspace=workspace)
        IssueSubscriber.objects.create(issue=target, subscriber=create_user, project=project, workspace=workspace)
        backend = ComplexFilterBackend()

        def run(filters):
            return names(backend.filter_queryset(request_with(filters), items.queryset, VIEW))

        for key, value in (
            ("assignee_id", create_user.id),
            ("label_id", label.id),
            ("cycle_id", cycle.id),
            ("module_id", module.id),
            ("mention_id", create_user.id),
            ("subscriber_id", create_user.id),
        ):
            assert run({key: str(value)}) == ["urgent todo"], key
            assert run({f"{key}__in": str(value)}) == ["urgent todo"], key
        assert run({"not": {"label_id": str(label.id)}}) == ["high todo", "low done"]
        Issue.objects.filter(pk=items.low_done.pk).update(archived_at=timezone.now())
        archived = backend.filter_queryset(
            request_with({"is_archived": True}), Issue.all_objects.filter(project=project), VIEW
        )
        assert names(archived) == ["low done"]
        assert len(run({"is_archived": False})) == 2
