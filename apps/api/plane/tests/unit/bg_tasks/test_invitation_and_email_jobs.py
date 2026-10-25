"""Invitation and email-change emails: one message to the right address with a working link; bad input sends none."""

from uuid import uuid4

import pytest
from django.core import mail

from plane.bgtasks.project_invitation_task import project_invitation
from plane.bgtasks.user_email_update_task import send_email_update_confirmation, send_email_update_magic_code
from plane.bgtasks.workspace_invitation_task import workspace_invitation
from plane.db.models import Project, ProjectMemberInvite, WorkspaceMemberInvite

SITE = "https://eaglelion.test"


@pytest.mark.unit
class TestInvitationEmails:
    @pytest.mark.django_db
    def test_workspace_invitation(self, workspace, create_user):
        token = uuid4().hex
        invite = WorkspaceMemberInvite.objects.create(
            workspace=workspace, email="new@example.com", token=token, role=15
        )
        workspace_invitation("new@example.com", workspace.id, token, SITE, create_user.email)
        assert len(mail.outbox) == 1
        message = mail.outbox[0]
        assert message.to == ["new@example.com"] and workspace.name in message.subject
        body = message.alternatives[0][0]
        assert f"{SITE}/workspace-invitations/?invitation_id={invite.id}" in body.replace("&amp;", "&")
        invite.refresh_from_db()
        assert invite.message  # the text that was sent is kept with the invitation

    @pytest.mark.django_db
    def test_project_invitation(self, workspace, create_user):
        project = Project.objects.create(name="Ops", identifier="OPI", workspace=workspace)
        token = uuid4().hex
        invite = ProjectMemberInvite.objects.create(
            project=project, workspace=workspace, email="new@example.com", token=token, role=15
        )
        project_invitation("new@example.com", project.id, token, SITE, create_user.email)
        assert len(mail.outbox) == 1 and "Ops" in mail.outbox[0].subject
        assert f"invitation_id={invite.id}" in mail.outbox[0].alternatives[0][0].replace("&amp;", "&")

    @pytest.mark.django_db
    def test_nothing_is_sent_for_unknown_invitations(self, workspace, create_user):
        workspace_invitation("x@example.com", workspace.id, "no-such-token", SITE, create_user.email)
        project_invitation("x@example.com", uuid4(), "no-such-token", SITE, create_user.email)
        assert mail.outbox == []


@pytest.mark.unit
class TestEmailChangeEmails:
    @pytest.mark.django_db
    def test_code_and_confirmation(self, db):
        send_email_update_magic_code("next@example.com", "482913")
        assert mail.outbox[-1].to == ["next@example.com"] and "482913" in mail.outbox[-1].alternatives[0][0]
        send_email_update_confirmation("next@example.com")
        assert len(mail.outbox) == 2 and mail.outbox[-1].to == ["next@example.com"]


@pytest.mark.unit
class TestAccountEmails:
    @pytest.mark.django_db
    def test_welcome_activation_deactivation_and_sign_in_code(self, workspace, create_user):
        from plane.bgtasks.direct_user_welcome_email_task import direct_user_welcome_email
        from plane.bgtasks.magic_link_code_task import magic_link
        from plane.bgtasks.user_activation_email_task import user_activation_email
        from plane.bgtasks.user_deactivation_email_task import user_deactivation_email

        direct_user_welcome_email(SITE, create_user.id, workspace.id, create_user.id)
        assert workspace.name in mail.outbox[-1].subject and mail.outbox[-1].to == [create_user.email]
        user_activation_email(SITE, create_user.id)
        assert "activated" in mail.outbox[-1].subject
        user_deactivation_email(SITE, create_user.id)
        assert "deactivated" in mail.outbox[-1].subject
        magic_link("someone@example.com", "magic_someone@example.com", "345612")
        assert mail.outbox[-1].to == ["someone@example.com"] and "345612" in mail.outbox[-1].alternatives[0][0]
        assert len(mail.outbox) == 4

    @pytest.mark.django_db
    def test_unknown_people_get_nothing(self, workspace):
        from plane.bgtasks.direct_user_welcome_email_task import direct_user_welcome_email
        from plane.bgtasks.user_activation_email_task import user_activation_email
        from plane.bgtasks.user_deactivation_email_task import user_deactivation_email

        direct_user_welcome_email(SITE, uuid4(), workspace.id, uuid4())
        user_activation_email(SITE, uuid4())
        user_deactivation_email(SITE, uuid4())
        assert mail.outbox == []
