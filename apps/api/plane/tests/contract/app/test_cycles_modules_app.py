"""Sprints (cycles) and modules through the app API: life cycle, work items, progress, archive and who may do what."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Cycle, CycleIssue, Issue, Label, Module, ModuleIssue, Project, ProjectMember, State, User
from plane.db.models import WorkspaceMember


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Sprints", identifier="SPR", workspace=workspace, created_by=create_user, cycle_view=True, module_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    done = State.objects.create(name="Done", project=project, workspace=workspace, group="completed")
    issues = [Issue.objects.create(name=f"Item {n}", project=project, state=state) for n in range(3)]
    guest = make_user("guest")
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
    outsider = make_user("outsider")
    WorkspaceMember.objects.create(workspace=workspace, member=outsider, role=15)
    base = f"/api/workspaces/{workspace.slug}/projects/{project.id}"
    return {
        "project": project,
        "user": create_user,
        "issues": issues,
        "done": done,
        "base": base,
        "admin": client_for(create_user),
        "guest": client_for(guest),
        "outsider": client_for(outsider),
    }


def dates(start_days, length=13):
    today = timezone.now().date()
    return {
        "start_date": (today + timedelta(days=start_days)).isoformat(),
        "end_date": (today + timedelta(days=start_days + length)).isoformat(),
    }


@pytest.mark.contract
class TestCycles:
    @pytest.mark.django_db
    def test_a_running_sprint_keeps_its_start_but_cannot_move_into_the_past(self, setup):
        admin, base = setup["admin"], setup["base"]
        running = Cycle.objects.create(name="Running", project=setup["project"], owned_by=setup["user"], **dates(-3))
        url = f"{base}/cycles/{running.id}/"
        # the end moves later; the start it already has (in the past) is sent along unchanged and accepted
        kept = admin.patch(url, {**dates(-3, length=20)}, format="json")
        assert kept.status_code == status.HTTP_200_OK, kept.data
        # a new start before today is refused
        moved = admin.patch(url, {**dates(-5, length=20)}, format="json")
        assert moved.status_code == status.HTTP_400_BAD_REQUEST
        assert "start_date" in moved.data

    @pytest.mark.django_db
    def test_life_cycle(self, setup):
        admin, base = setup["admin"], setup["base"]
        # a sprint can't be planned in the past; one starting today is fine (and running)
        past = admin.post(f"{base}/cycles/", {"name": "Late", **dates(-2)}, format="json")
        assert past.status_code == status.HTTP_400_BAD_REQUEST
        assert "start_date" in past.data
        created = admin.post(f"{base}/cycles/", {"name": "Sprint 1", **dates(0)}, format="json")
        assert created.status_code == status.HTTP_201_CREATED, created.data
        cycle_id = created.data["id"]

        # only one of the two dates is refused
        half = admin.post(f"{base}/cycles/", {"name": "Half", "start_date": dates(0)["start_date"]}, format="json")
        assert half.status_code == status.HTTP_400_BAD_REQUEST

        added = admin.post(
            f"{base}/cycles/{cycle_id}/cycle-issues/",
            {"issues": [str(issue.id) for issue in setup["issues"]]},
            format="json",
        )
        assert added.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), added.data
        assert CycleIssue.objects.filter(cycle_id=cycle_id).count() == 3
        Issue.objects.filter(pk=setup["issues"][0].pk).update(state=setup["done"])

        for view in ("all", "current", "upcoming", "completed", "draft", "incomplete"):
            listed = admin.get(f"{base}/cycles/", {"cycle_view": view})
            assert listed.status_code == status.HTTP_200_OK, (view, listed.data)
        assert admin.get(f"{base}/cycles/{cycle_id}/").status_code == status.HTTP_200_OK
        assert admin.get(f"{base}/cycles/{cycle_id}/cycle-issues/").status_code == status.HTTP_200_OK
        progress = admin.get(f"{base}/cycles/{cycle_id}/progress/")
        assert progress.status_code == status.HTTP_200_OK
        for kind in ("issues", "points"):
            analytics = admin.get(f"{base}/cycles/{cycle_id}/analytics/", {"type": kind})
            assert analytics.status_code == status.HTTP_200_OK, (kind, analytics.data)

        renamed = admin.patch(f"{base}/cycles/{cycle_id}/", {"name": "Sprint One"}, format="json")
        assert renamed.status_code == status.HTTP_200_OK
        assert Cycle.objects.get(pk=cycle_id).name == "Sprint One"

        check = admin.post(f"{base}/cycles/date-check/", dates(0), format="json")
        assert check.status_code == status.HTTP_200_OK
        assert check.data["status"] is False  # overlaps Sprint One

        assert admin.post(f"{base}/user-favorite-cycles/", {"cycle": cycle_id}, format="json").status_code == 204
        assert admin.delete(f"{base}/user-favorite-cycles/{cycle_id}/").status_code == 204

        assert admin.get(f"{base}/cycles/{cycle_id}/user-properties/").status_code == status.HTTP_200_OK
        props = admin.patch(
            f"{base}/cycles/{cycle_id}/user-properties/", {"display_filters": {"group_by": "state"}}, format="json"
        )
        assert props.status_code == status.HTTP_201_CREATED

        removed = admin.delete(f"{base}/cycles/{cycle_id}/cycle-issues/{setup['issues'][2].id}/")
        assert removed.status_code == status.HTTP_204_NO_CONTENT
        assert admin.delete(f"{base}/cycles/{cycle_id}/").status_code == status.HTTP_204_NO_CONTENT
        assert not Cycle.objects.filter(pk=cycle_id).exists()

    @pytest.mark.django_db
    def test_unfinished_work_moves_to_the_next_sprint(self, setup):
        admin, base = setup["admin"], setup["base"]
        old = Cycle.objects.create(name="Old", project=setup["project"], owned_by=setup["user"], **dates(-30))
        new = Cycle.objects.create(name="New", project=setup["project"], owned_by=setup["user"], **dates(1))
        for issue in setup["issues"]:
            CycleIssue.objects.create(cycle=old, issue=issue, project=setup["project"])
        Issue.objects.filter(pk=setup["issues"][0].pk).update(state=setup["done"])
        moved = admin.post(f"{base}/cycles/{old.id}/transfer-issues/", {"new_cycle_id": str(new.id)}, format="json")
        assert moved.status_code == status.HTTP_200_OK, moved.data
        assert CycleIssue.objects.filter(cycle=new).count() == 2
        missing = admin.post(f"{base}/cycles/{old.id}/transfer-issues/", {}, format="json")
        assert missing.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_archive_and_restore_a_finished_sprint(self, setup):
        admin, base = setup["admin"], setup["base"]
        finished = Cycle.objects.create(name="Finished", project=setup["project"], owned_by=setup["user"], **dates(-30))
        archived = admin.post(f"{base}/cycles/{finished.id}/archive/")
        assert archived.status_code == status.HTTP_200_OK, archived.data
        assert admin.get(f"{base}/archived-cycles/").status_code == status.HTTP_200_OK
        assert admin.get(f"{base}/archived-cycles/{finished.id}/").status_code == status.HTTP_200_OK
        assert admin.delete(f"{base}/cycles/{finished.id}/archive/").status_code == status.HTTP_204_NO_CONTENT
        running = Cycle.objects.create(name="Running", project=setup["project"], owned_by=setup["user"], **dates(-1))
        assert admin.post(f"{base}/cycles/{running.id}/archive/").status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_who_may_change_sprints(self, setup):
        base = setup["base"]
        assert setup["guest"].post(f"{base}/cycles/", {"name": "x"}, format="json").status_code == 403
        assert setup["outsider"].get(f"{base}/cycles/").status_code == 403
        cycle = Cycle.objects.create(name="Mine", project=setup["project"], owned_by=setup["user"], **dates(0))
        assert setup["guest"].delete(f"{base}/cycles/{cycle.id}/").status_code == 403
        assert Cycle.objects.filter(pk=cycle.pk).exists()

    @pytest.mark.django_db
    def test_a_finished_sprint_only_changes_its_order(self, setup):
        base = setup["base"]
        done = Cycle.objects.create(
            name="Done",
            project=setup["project"],
            workspace=setup["project"].workspace,
            owned_by=setup["user"],
            start_date=timezone.now() - timedelta(days=14),
            end_date=timezone.now() - timedelta(days=7),
        )
        admin = setup["admin"]
        assert admin.patch(f"{base}/cycles/{done.id}/", {"name": "Rewritten"}, format="json").status_code == 400
        sneaky = admin.patch(f"{base}/cycles/{done.id}/", {"name": "Rewritten", "sort_order": 3}, format="json")
        assert sneaky.status_code == 200
        done.refresh_from_db()
        assert done.name == "Done" and done.sort_order == 3

    @pytest.mark.django_db
    def test_date_check_and_missing_sprints(self, setup):
        base, admin = setup["base"], setup["admin"]
        assert admin.post(f"{base}/cycles/date-check/", {}, format="json").status_code == 400
        free = admin.post(f"{base}/cycles/date-check/", dates(400), format="json")
        assert free.status_code == 200 and free.data == {"status": True}
        assert admin.get(f"{base}/cycles/{uuid4()}/progress/").status_code == 404
        undated = Cycle.objects.create(
            name="Draft", project=setup["project"], workspace=setup["project"].workspace, owned_by=setup["user"]
        )
        assert admin.get(f"{base}/cycles/{undated.id}/analytics/").status_code == 400


@pytest.mark.contract
class TestModules:
    @pytest.mark.django_db
    def test_priority_and_labels(self, setup, workspace):
        admin, base, project = setup["admin"], setup["base"], setup["project"]
        mine = Label.objects.create(name="Backend", project=project, workspace=workspace)
        other_project = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        theirs = Label.objects.create(name="Elsewhere", project=other_project, workspace=workspace)
        created = admin.post(
            f"{base}/modules/",
            {"name": "Payments", "priority": "high", "label_ids": [str(mine.id), str(theirs.id)]},
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        # another project's label is left out
        assert created.data["priority"] == "high" and [str(i) for i in created.data["label_ids"]] == [str(mine.id)]
        module_id = created.data["id"]
        updated = admin.patch(f"{base}/modules/{module_id}/", {"priority": "urgent", "label_ids": []}, format="json")
        assert updated.status_code == status.HTTP_200_OK
        listed = next(row for row in admin.get(f"{base}/modules/").data if row["id"] == module_id)
        assert listed["priority"] == "urgent" and list(listed["label_ids"]) == []
        assert admin.patch(f"{base}/modules/{module_id}/", {"priority": "nope"}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_life_cycle(self, setup):
        admin, base = setup["admin"], setup["base"]
        created = admin.post(f"{base}/modules/", {"name": "Payments"}, format="json")
        assert created.status_code == status.HTTP_201_CREATED, created.data
        module_id = created.data["id"]
        duplicate = admin.post(f"{base}/modules/", {"name": "Payments"}, format="json")
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST

        added = admin.post(
            f"{base}/modules/{module_id}/issues/", {"issues": [str(i.id) for i in setup["issues"]]}, format="json"
        )
        assert added.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), added.data
        assert ModuleIssue.objects.filter(module_id=module_id).count() == 3
        per_item = admin.post(
            f"{base}/issues/{setup['issues'][0].id}/modules/", {"modules": [module_id]}, format="json"
        )
        assert per_item.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), per_item.data

        assert admin.get(f"{base}/modules/").status_code == status.HTTP_200_OK
        detail = admin.get(f"{base}/modules/{module_id}/")
        assert detail.status_code == status.HTTP_200_OK
        assert admin.get(f"{base}/modules/{module_id}/issues/").status_code == status.HTTP_200_OK
        updated = admin.patch(f"{base}/modules/{module_id}/", {"status": "in-progress"}, format="json")
        assert updated.status_code == status.HTTP_200_OK, updated.data

        link = admin.post(
            f"{base}/modules/{module_id}/module-links/", {"url": "https://example.com/spec", "title": "Spec"}
        )
        assert link.status_code == status.HTTP_201_CREATED, link.data
        assert admin.get(f"{base}/modules/{module_id}/module-links/").status_code == status.HTTP_200_OK
        assert admin.delete(f"{base}/modules/{module_id}/module-links/{link.data['id']}/").status_code == 204

        assert admin.post(f"{base}/user-favorite-modules/", {"module": module_id}, format="json").status_code == 204
        assert admin.delete(f"{base}/user-favorite-modules/{module_id}/").status_code == 204
        assert admin.get(f"{base}/modules/{module_id}/user-properties/").status_code == status.HTTP_200_OK
        props = admin.patch(
            f"{base}/modules/{module_id}/user-properties/", {"display_filters": {"group_by": "state"}}, format="json"
        )
        assert props.status_code == status.HTTP_201_CREATED

        removed = admin.delete(f"{base}/modules/{module_id}/issues/{setup['issues'][2].id}/")
        assert removed.status_code == status.HTTP_204_NO_CONTENT
        assert admin.delete(f"{base}/modules/{module_id}/").status_code == status.HTTP_204_NO_CONTENT
        assert not Module.objects.filter(pk=module_id).exists()

    @pytest.mark.django_db
    def test_its_status_follows_its_work_items(self, setup):
        admin, base, items = setup["admin"], setup["base"], setup["issues"]
        module = Module.objects.create(name="Wallet", project=setup["project"], status="in-progress")
        stopped = Module.objects.create(name="Dropped", project=setup["project"], status="cancelled")
        added = admin.post(
            f"{base}/modules/{module.id}/issues/", {"issues": [str(items[0].id), str(items[1].id)]}, format="json"
        )
        assert added.status_code == status.HTTP_201_CREATED
        ModuleIssue.objects.create(module=stopped, issue=items[0], project=setup["project"])
        todo = items[0].state

        def status_of(m):
            m.refresh_from_db()
            return m.status

        items[0].state = setup["done"]
        items[0].save()
        assert status_of(module) == "in-progress"
        items[1].state = setup["done"]
        items[1].save()
        # all its work done: Completed; a cancelled module stays cancelled
        assert status_of(module) == "completed" and status_of(stopped) == "cancelled"
        items[1].state = todo
        items[1].save()
        assert status_of(module) == "in-progress"
        # the open one taken out: the rest is done
        assert admin.delete(f"{base}/modules/{module.id}/issues/{items[1].id}/").status_code == 204
        assert status_of(module) == "completed"
        # new work added to a completed module reopens it
        assert (
            admin.post(f"{base}/modules/{module.id}/issues/", {"issues": [str(items[2].id)]}, format="json").status_code
            == 201
        )
        assert status_of(module) == "in-progress"

    @pytest.mark.django_db
    def test_archive_and_restore(self, setup):
        admin, base = setup["admin"], setup["base"]
        module = Module.objects.create(name="Done work", project=setup["project"], status="completed")
        assert admin.post(f"{base}/modules/{module.id}/archive/").status_code == status.HTTP_200_OK
        assert admin.get(f"{base}/archived-modules/").status_code == status.HTTP_200_OK
        assert admin.delete(f"{base}/modules/{module.id}/archive/").status_code == status.HTTP_204_NO_CONTENT
        open_module = Module.objects.create(name="Open", project=setup["project"], status="in-progress")
        assert admin.post(f"{base}/modules/{open_module.id}/archive/").status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_who_may_change_modules(self, setup):
        base = setup["base"]
        assert setup["guest"].post(f"{base}/modules/", {"name": "x"}, format="json").status_code == 403
        assert setup["outsider"].get(f"{base}/modules/").status_code == 403

    @pytest.mark.django_db
    def test_lead_and_members_come_from_the_project(self, setup):
        base, admin = setup["base"], setup["admin"]
        outsider = WorkspaceMember.objects.get(
            workspace=setup["project"].workspace, member__first_name="outsider"
        ).member
        refused = admin.post(f"{base}/modules/", {"name": "Billing", "lead_id": str(outsider.id)}, format="json")
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        created = admin.post(
            f"{base}/modules/",
            {
                "name": "Billing",
                "lead_id": str(setup["user"].id),
                "member_ids": [str(setup["user"].id), str(outsider.id)],
            },
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        module = Module.objects.get(pk=created.data["id"])
        assert list(module.members.values_list("id", flat=True)) == [setup["user"].id]
        moved = admin.patch(f"{base}/modules/{module.id}/", {"lead_id": str(outsider.id)}, format="json")
        assert moved.status_code == status.HTTP_400_BAD_REQUEST
        # a lead who has since left the project doesn't block other edits
        Module.objects.filter(pk=module.pk).update(lead=outsider)
        kept = admin.patch(
            f"{base}/modules/{module.id}/", {"name": "Billing v2", "lead_id": str(outsider.id)}, format="json"
        )
        assert kept.status_code == status.HTTP_200_OK, kept.data


@pytest.mark.contract
class TestFinishedSprintSnapshots:
    """A finished sprint whose open work moved on keeps its numbers in a snapshot."""

    @pytest.mark.django_db
    def test_progress_and_charts_come_from_the_snapshot(self, setup):
        admin, base = setup["admin"], setup["base"]
        today = timezone.now()
        snapshot = {
            "backlog_issues": 1,
            "unstarted_issues": 2,
            "started_issues": 3,
            "cancelled_issues": 0,
            "completed_issues": 4,
            "total_issues": 10,
            "distribution": {"labels": [{"label_name": "bug"}], "assignees": [], "completion_chart": {"x": 1}},
        }
        cycle = Cycle.objects.create(
            name="Done sprint",
            project=setup["project"],
            owned_by=setup["user"],
            start_date=today - timedelta(days=20),
            end_date=today - timedelta(days=6),
            progress_snapshot=snapshot,
        )
        progress = admin.get(f"{base}/cycles/{cycle.id}/progress/")
        assert progress.status_code == 200, progress.data
        assert progress.data["completed_issues"] == 4 and progress.data["total_issues"] == 10
        charts = admin.get(f"{base}/cycles/{cycle.id}/analytics/")
        assert charts.status_code == 200
        assert charts.data == {"labels": [{"label_name": "bug"}], "assignees": [], "completion_chart": {"x": 1}}

    @pytest.mark.django_db
    def test_archived_or_missing_sprints_cant_be_edited(self, setup):
        admin, base = setup["admin"], setup["base"]
        today = timezone.now()
        archived = Cycle.objects.create(
            name="Old",
            project=setup["project"],
            owned_by=setup["user"],
            start_date=today - timedelta(days=20),
            end_date=today - timedelta(days=6),
            archived_at=today,
        )
        assert admin.patch(f"{base}/cycles/{archived.id}/", {"name": "New"}, format="json").status_code == 400
        assert admin.patch(f"{base}/cycles/{uuid4()}/", {"name": "New"}, format="json").status_code == 404
        assert Cycle.objects.get(pk=archived.pk).name == "Old"
