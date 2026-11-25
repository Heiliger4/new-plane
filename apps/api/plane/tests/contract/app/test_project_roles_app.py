"""
A project's roles (project leads, CTOs, Project Managers, default assignees) and a teamspace's leads: each holds
several of the project's members, and the dashboard and its team structure show all of them.
"""

from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    IssueAssignee,
    Project,
    ProjectMember,
    ProjectTeam,
    State,
    User,
    WorkspaceMember,
    WorkspaceRole,
)
from plane.utils.permissions.access import ensure_roles
from plane.utils.project_roles import set_project_people, set_team_leads


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="CBE SUPERAPP", identifier="CBE", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


def person(workspace, project=None):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"role-{uid}@eaglelionsystems.com", username=f"role_{uid}", first_name="R")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
    return user


def project_url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/"


def ids(*people):
    return sorted(str(user.id) for user in people)


@pytest.mark.contract
class TestProjectRoles:
    @pytest.mark.django_db
    def test_every_role_holds_several_project_members(self, session_client, workspace, project):
        a, b, c = person(workspace, project), person(workspace, project), person(workspace, project)
        response = session_client.patch(
            project_url(project),
            {
                "project_leads": [str(a.id), str(b.id)],
                "ctos": [str(b.id), str(c.id)],
                "project_managers": [str(a.id), str(c.id)],
                "default_assignees": [str(c.id), str(a.id)],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        project.refresh_from_db()
        assert ids(*project.project_leads.all()) == ids(a, b)
        assert ids(*project.ctos.all()) == ids(b, c)
        assert ids(*project.project_managers.all()) == ids(a, c)
        assert ids(*project.default_assignees.all()) == ids(a, c)
        # the single fields older code reads hold the first picked
        assert (project.project_lead_id, project.default_assignee_id) == (a.id, c.id)

        # emptied again
        assert session_client.patch(project_url(project), {"ctos": []}, format="json").status_code == 200
        assert session_client.patch(project_url(project), {"project_leads": []}, format="json").status_code == 200
        project.refresh_from_db()
        assert project.ctos.count() == 0 and project.project_lead_id is None
        assert ids(*project.project_managers.all()) == ids(a, c)

    @pytest.mark.django_db
    def test_the_project_list_returns_the_role_lists(self, session_client, workspace, project):
        a, b = person(workspace, project), person(workspace, project)
        set_project_people(project, "ctos", [a, b])
        rows = session_client.get(f"/api/workspaces/{workspace.slug}/projects/").data
        row = next(row for row in rows if str(row["id"]) == str(project.id))
        assert sorted(str(user_id) for user_id in row["ctos"]) == ids(a, b)
        assert row["project_managers"] == []

    @pytest.mark.django_db
    def test_only_people_in_the_project_can_hold_them(self, session_client, workspace, project):
        member, outsider = person(workspace, project), person(workspace)
        refused = session_client.patch(
            project_url(project), {"project_managers": [str(member.id), str(outsider.id)]}, format="json"
        )
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert "members of this project" in str(refused.data)
        # someone who left the project doesn't count either
        former = person(workspace, project)
        ProjectMember.objects.filter(project=project, member=former).update(is_active=False)
        assert session_client.patch(project_url(project), {"ctos": [str(former.id)]}, format="json").status_code == 400
        assert project.ctos.count() == 0 and project.project_managers.count() == 0

    @pytest.mark.django_db
    def test_new_work_items_go_to_every_default_assignee(self, session_client, workspace, project):
        a, b = person(workspace, project), person(workspace, project)
        set_project_people(project, "default_assignees", [a, b])
        State.objects.create(project=project, workspace=workspace, name="Todo", group="unstarted", default=True)
        response = session_client.post(f"{project_url(project)}issues/", {"name": "New"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        issue = Issue.objects.get(pk=response.data["id"])
        assert ids(*User.objects.filter(id__in=IssueAssignee.objects.filter(issue=issue).values("assignee_id"))) == ids(
            a, b
        )

    @pytest.mark.django_db
    def test_they_appear_on_the_dashboard_once_set(self, session_client, workspace, project, create_user):
        ensure_roles(workspace.id)
        WorkspaceRole.objects.filter(workspace=workspace, key="admin").update(permissions=["dashboard.view_executive"])
        url = f"/api/workspaces/{workspace.slug}/dashboard/projects/{project.id}/"
        detail = session_client.get(url).data
        titles = [lead["title"] for lead in detail["leads"]]
        assert "CTO" not in titles and "Project Manager" not in titles
        assert (detail["cto_ids"], detail["project_manager_ids"]) == ([], [])

        cto, other_cto, manager = person(workspace, project), person(workspace, project), person(workspace, project)
        set_project_people(project, "project_leads", [create_user])
        set_project_people(project, "ctos", [cto, other_cto])
        set_project_people(project, "project_managers", [manager])
        detail = session_client.get(url).data
        # the team structure gets them directly too
        assert (sorted(detail["cto_ids"]), detail["project_manager_ids"]) == (ids(cto, other_cto), [str(manager.id)])
        assert [(lead["title"], sorted(lead["member_ids"])) for lead in detail["leads"][:3]] == [
            ("Project lead", [str(create_user.id)]),
            ("CTO", ids(cto, other_cto)),
            ("Project Manager", [str(manager.id)]),
        ]


@pytest.mark.contract
class TestTeamspaceLeads:
    @pytest.fixture
    def teamspace(self, workspace, project):
        Project.objects.filter(pk=project.pk).update(teamspace_view=True)
        department = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        return ProjectTeam.objects.create(project=project, global_team=department, name="Backend")

    def team_url(self, project, team):
        return f"{project_url(project)}teams/{team.id}/"

    @pytest.mark.django_db
    def test_a_teamspace_has_several_leads_from_its_members(self, session_client, workspace, project, teamspace):
        a, b, outsider = person(workspace, project), person(workspace, project), person(workspace, project)
        for user in (a, b):
            GlobalTeamMember.objects.create(workspace=workspace, team=teamspace.global_team, member=user)
        from plane.utils.global_teams import sync_project_teamspaces

        sync_project_teamspaces([project.id])
        response = session_client.patch(
            self.team_url(project, teamspace), {"lead_ids": [str(a.id), str(b.id)]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert sorted(response.data["lead_ids"]) == ids(a, b)
        teamspace.refresh_from_db()
        assert teamspace.lead_id in (a.id, b.id)

        # only the teamspace's own people can lead it
        refused = session_client.patch(
            self.team_url(project, teamspace), {"lead_ids": [str(outsider.id)]}, format="json"
        )
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        # the older single form still works
        response = session_client.patch(self.team_url(project, teamspace), {"lead_id": str(b.id)}, format="json")
        assert response.data["lead_ids"] == [str(b.id)]

    @pytest.mark.django_db
    def test_a_lead_who_leaves_the_department_stops_leading(self, workspace, project, teamspace):
        from plane.utils.global_teams import sync_project_teamspaces

        a, b = person(workspace, project), person(workspace, project)
        for user in (a, b):
            GlobalTeamMember.objects.create(workspace=workspace, team=teamspace.global_team, member=user)
        sync_project_teamspaces([project.id])
        set_team_leads(teamspace, [a, b])
        GlobalTeamMember.objects.filter(team=teamspace.global_team, member=a).delete()
        sync_project_teamspaces([project.id])
        teamspace.refresh_from_db()
        assert ids(*teamspace.leads.all()) == [str(b.id)] and teamspace.lead_id == b.id
