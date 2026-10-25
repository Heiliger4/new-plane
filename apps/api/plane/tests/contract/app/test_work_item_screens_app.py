"""Work item screens: lists by id and by change time, missing items, guests, bulk delete and bulk date moves."""

from datetime import date, timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture(autouse=True)
def quiet():
    with (
        mock.patch("plane.app.views.issue.base.issue_activity.delay"),
        mock.patch("plane.app.views.issue.base.recent_visited_task.delay"),
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
    ):
        yield


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Screens", identifier="SCR", workspace=workspace, created_by=create_user, guest_view_all_features=False
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    issues = [Issue.objects.create(name=f"Item {n}", project=project, state=state) for n in range(3)]
    uid = uuid4().hex[:6]
    guest = User.objects.create(email=f"sg-{uid}@eaglelionsystems.com", username=f"sg_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
    admin, guest_client = APIClient(), APIClient()
    admin.force_authenticate(user=create_user)
    guest_client.force_authenticate(user=guest)
    return {
        "admin": admin,
        "guest": guest_client,
        "issues": issues,
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


@pytest.mark.contract
class TestWorkItemScreens:
    @pytest.mark.django_db
    def test_lists_by_id_and_by_change_time(self, setup):
        admin, base = setup["admin"], setup["base"]
        assert admin.get(f"{base}/issues/list/").status_code == 400
        ids = ",".join(str(issue.id) for issue in setup["issues"][:2])
        picked = admin.get(f"{base}/issues/list/", {"issues": ids, "fields": "id,name"})
        assert picked.status_code == 200 and len(picked.data) == 2
        since = (timezone.now() - timedelta(minutes=5)).isoformat()
        assert admin.get(f"{base}/issues/", {"updated_at__gt": since}).status_code == 200
        paged = admin.get(f"{base}/v2/issues/", {"updated_at__gt": since, "description": "true"})
        assert paged.status_code == 200
        assert admin.get(f"{base}/issues-detail/", {"updated_at__gt": since}).status_code == 200

    @pytest.mark.django_db
    def test_missing_items_and_guests(self, setup):
        admin, guest, base = setup["admin"], setup["guest"], setup["base"]
        assert admin.get(f"{base}/issues/{uuid4()}/").status_code == 404
        assert admin.patch(f"{base}/issues/{uuid4()}/", {"name": "x"}, format="json").status_code == 404
        assert guest.get(f"{base}/issues/{setup['issues'][0].id}/").status_code == 403
        paged = guest.get(f"{base}/v2/issues/")
        assert paged.status_code == 200 and "Item 0" not in str(paged.data)

    @pytest.mark.django_db
    def test_bulk_delete(self, setup):
        admin, base = setup["admin"], setup["base"]
        assert admin.delete(f"{base}/bulk-delete-issues/", {"issue_ids": []}, format="json").status_code == 400
        assert (
            setup["guest"]
            .delete(f"{base}/bulk-delete-issues/", {"issue_ids": [str(setup["issues"][0].id)]}, format="json")
            .status_code
            == 403
        )
        doomed = [str(issue.id) for issue in setup["issues"][:2]]
        assert admin.delete(f"{base}/bulk-delete-issues/", {"issue_ids": doomed}, format="json").status_code == 200
        assert Issue.objects.filter(pk__in=doomed).count() == 0

    @pytest.mark.django_db
    def test_bulk_date_moves(self, setup):
        admin, base = setup["admin"], setup["base"]
        item = setup["issues"][0]
        today = date.today()
        good = {
            "updates": [{"id": str(item.id), "start_date": str(today), "target_date": str(today + timedelta(days=3))}]
        }
        assert admin.post(f"{base}/issue-dates/", good, format="json").status_code == 200
        item.refresh_from_db()
        assert item.target_date == today + timedelta(days=3)
        backwards = {"updates": [{"id": str(item.id), "start_date": str(today + timedelta(days=9))}]}
        assert admin.post(f"{base}/issue-dates/", backwards, format="json").status_code == 400
        unknown = {"updates": [{"id": str(uuid4()), "start_date": str(today)}]}
        assert admin.post(f"{base}/issue-dates/", unknown, format="json").status_code == 200
