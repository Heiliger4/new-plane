"""Workspace admins are admins in every project they are in."""

from uuid import uuid4

import pytest

from plane.db.models import Project, ProjectMember, User, WorkspaceMember


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}")


@pytest.mark.contract
class TestWorkspaceAdminsAreProjectAdmins:
    @pytest.mark.django_db
    def test_joining_a_project_as_member_makes_them_admin(self, workspace):
        project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
        admin = make_user("admin")
        WorkspaceMember.objects.create(workspace=workspace, member=admin, role=20)
        membership = ProjectMember.objects.create(project=project, workspace=workspace, member=admin, role=15)
        membership.refresh_from_db()
        assert membership.role == 20

    @pytest.mark.django_db
    def test_a_project_role_change_keeps_them_admin(self, workspace):
        project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
        admin = make_user("admin")
        WorkspaceMember.objects.create(workspace=workspace, member=admin, role=20)
        membership = ProjectMember.objects.create(project=project, workspace=workspace, member=admin, role=20)
        membership.role = 15
        membership.save(update_fields=["role"])
        membership.refresh_from_db()
        assert membership.role == 20

    @pytest.mark.django_db
    def test_promotion_to_workspace_admin_upgrades_their_projects(self, workspace):
        projects = [Project.objects.create(name=f"P{i}", identifier=f"PR{i}", workspace=workspace) for i in range(2)]
        person = make_user("person")
        member = WorkspaceMember.objects.create(workspace=workspace, member=person, role=15)
        for project in projects:
            ProjectMember.objects.create(project=project, workspace=workspace, member=person, role=15)

        member.role = 20
        member.save()
        assert set(ProjectMember.objects.filter(member=person).values_list("role", flat=True)) == {20}

    @pytest.mark.django_db
    def test_members_keep_their_project_role(self, workspace):
        project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
        person = make_user("person")
        WorkspaceMember.objects.create(workspace=workspace, member=person, role=15)
        membership = ProjectMember.objects.create(project=project, workspace=workspace, member=person, role=15)
        membership.refresh_from_db()
        assert membership.role == 15
