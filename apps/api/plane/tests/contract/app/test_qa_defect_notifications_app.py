"""
The people a defect is assigned to hear about it: in the app (a notification that opens the defect), by email and on
Telegram, as the workspace's notification policy allows for "defect". The person who assigned it is not told.
"""

from unittest import mock

import pytest

from plane.db.models import Notification, WorkspaceNotificationSetting

from plane.db.models import ProjectMember, WorkspaceMember

from .test_qa_test_management_app import make_project, make_user, qa_url, quiet_tasks  # noqa: F401


@pytest.fixture
def project(db, workspace, create_user):
    return make_project(workspace, create_user, "NTF")


@pytest.fixture
def members(db, workspace, project):
    result = {}
    for key in ("qa", "qa2"):
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
        result[key] = user
    return result


def raise_defect(client, workspace, project, assignees):
    return client.post(
        qa_url(workspace, project, "bugs/"),
        {"name": "Login button does nothing", "priority": "high", "assignee_ids": [str(u.id) for u in assignees]},
        format="json",
    )


@pytest.fixture
def channels():
    with (
        mock.patch("plane.bgtasks.deadline_task.send_deadline_email.delay") as email,
        mock.patch("plane.bgtasks.deadline_task.send_deadline_telegram.delay") as telegram,
    ):
        yield {"email": email, "telegram": telegram}


@pytest.mark.contract
class TestDefectNotifications:
    @pytest.mark.django_db
    def test_assignees_hear_about_a_new_defect_on_every_channel(
        self, session_client, workspace, project, members, channels, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            response = raise_defect(session_client, workspace, project, [members["qa"], members["qa2"]])
        assert response.status_code == 201, response.data

        notes = Notification.objects.filter(entity_name="qa_bug", entity_identifier=response.data["id"])
        assert {str(n.receiver_id) for n in notes} == {str(members["qa"].id), str(members["qa2"].id)}
        note = notes.first()
        assert note.sender == "defect" and note.project_id == project.id
        assert note.data["defect"]["key"] == response.data["key"]
        assert note.data["defect"]["id"] == response.data["id"]
        assert "assigned you the defect" in note.title
        assert channels["email"].call_count == 2 and channels["telegram"].call_count == 2
        url = channels["email"].call_args.args[3]
        assert url.endswith(f"/projects/{project.id}/qa/defects/bugs/{response.data['id']}")

        # the inbox lists it
        inbox = session_client.get(f"/api/workspaces/{workspace.slug}/users/notifications/?type=all")
        assert inbox.status_code == 200

    @pytest.mark.django_db
    def test_only_people_added_later_hear_about_it_and_never_the_one_assigning(
        self, session_client, workspace, project, members, channels, django_capture_on_commit_callbacks, create_user
    ):
        with django_capture_on_commit_callbacks(execute=True):
            bug = raise_defect(session_client, workspace, project, [members["qa"], create_user]).data
        assert Notification.objects.filter(entity_identifier=bug["id"]).count() == 1

        with django_capture_on_commit_callbacks(execute=True):
            changed = session_client.patch(
                qa_url(workspace, project, f"bugs/{bug['id']}/"),
                {"assignee_ids": [str(members["qa"].id), str(members["qa2"].id)]},
                format="json",
            )
        assert changed.status_code == 200, changed.data
        receivers = list(Notification.objects.filter(entity_identifier=bug["id"]).values_list("receiver_id", flat=True))
        assert sorted(map(str, receivers)) == sorted([str(members["qa"].id), str(members["qa2"].id)])

    @pytest.mark.django_db
    def test_the_workspace_policy_can_turn_a_channel_off(
        self, session_client, workspace, project, members, channels, django_capture_on_commit_callbacks
    ):
        WorkspaceNotificationSetting.objects.update_or_create(
            workspace=workspace, defaults={"in_app": {"defect": False}, "email": {"defect": False}}
        )
        with django_capture_on_commit_callbacks(execute=True):
            response = raise_defect(session_client, workspace, project, [members["qa"]])
        assert response.status_code == 201, response.data
        assert not Notification.objects.filter(entity_identifier=response.data["id"]).exists()
        assert channels["email"].call_count == 0 and channels["telegram"].call_count == 1
