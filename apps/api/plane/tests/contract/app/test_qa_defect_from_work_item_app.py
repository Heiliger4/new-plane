"""
Add to defect: a defect raised from a work item, with the service's test cases it covers. Shown only when the project's
Issue tracker settings turn it on, and only in the states they choose.
"""

from uuid import uuid4

import pytest

from plane.db.models import (
    GlobalTeam,
    Issue,
    IssueAssignee,
    ProjectMember,
    ProjectTeam,
    QaBug,
    QaProjectSettings,
    State,
    User,
    WorkspaceMember,
)

from .test_qa_test_management_app import make_case, make_project, make_service, qa_url, quiet_tasks  # noqa: F401


@pytest.fixture
def setup(db, workspace, create_user):
    project = make_project(workspace, create_user, "DEF")
    review = State.objects.create(name="Code Review", project=project, workspace=workspace, group="started")
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    item = Issue.objects.create(name="Pay bills screen", project=project, state=review)
    service = make_service(project)
    cases = [make_case(service, n) for n in (1, 2, 3)]
    other = make_case(make_service(project, name="Cards", order=2000), 1)
    return {"project": project, "review": review, "todo": todo, "item": item, "service": service, "cases": cases,
            "other_case": other}  # fmt: skip


def turn_on(setup, states=()):
    QaProjectSettings.objects.filter(project=setup["project"]).update(
        defect_from_work_item=True, defect_from_work_item_state_ids=[str(s.id) for s in states]
    )


def raise_defect(client, workspace, setup, **extra):
    body = {
        "source_issue_id": str(setup["item"].id),
        "service_id": str(setup["service"].id),
        "module_id": str(setup["service"].module_id),
        "case_ids": [str(c.id) for c in setup["cases"][:2]],
        "name": "Bill total is wrong",
        "priority": "high",
        **extra,
    }
    return client.post(qa_url(workspace, setup["project"], "bugs/"), body, format="json")


@pytest.mark.contract
class TestTheSetting:
    @pytest.mark.django_db
    def test_admins_turn_it_on_for_chosen_states(self, session_client, workspace, setup):
        url = qa_url(workspace, setup["project"], "settings/")
        assert session_client.get(url).data["defect_from_work_item"] is False
        response = session_client.patch(
            url,
            {"defect_from_work_item": True, "defect_from_work_item_state_ids": [str(setup["review"].id)]},
            format="json",
        )
        assert response.status_code == 200, response.data
        assert response.data["defect_from_work_item"] is True
        assert response.data["defect_from_work_item_state_ids"] == [str(setup["review"].id)]

    @pytest.mark.django_db
    def test_only_this_projects_states(self, session_client, workspace, setup, create_user):
        elsewhere = make_project(workspace, create_user, "ELS")
        foreign = State.objects.create(name="Done", project=elsewhere, workspace=workspace, group="completed")
        response = session_client.patch(
            qa_url(workspace, setup["project"], "settings/"),
            {"defect_from_work_item_state_ids": [str(foreign.id)]},
            format="json",
        )
        assert response.status_code == 400


@pytest.mark.contract
class TestRaisingADefect:
    @pytest.mark.django_db
    def test_one_defect_for_the_work_item_and_the_checked_cases(self, session_client, workspace, setup):
        turn_on(setup, [setup["review"]])
        response = raise_defect(session_client, workspace, setup)
        assert response.status_code == 201, response.data
        bug = QaBug.objects.get(pk=response.data["id"])
        assert bug.source_issue_id == setup["item"].id and bug.service_id == setup["service"].id
        assert {c.id for c in bug.cases.all()} == {c.id for c in setup["cases"][:2]}
        assert response.data["source_issue"]["key"] == f"DEF-{setup['item'].sequence_id}"
        assert [c["key"] for c in response.data["cases"]] == ["TC-1", "TC-2"]

        listed = session_client.get(qa_url(workspace, setup["project"], f"work-items/{setup['item'].id}/defects/"))
        assert listed.status_code == 200
        assert [b["id"] for b in listed.data] == [response.data["id"]]

        # the counts every work item list shows, in one request
        assert raise_defect(session_client, workspace, setup).status_code == 201
        counts = session_client.get(qa_url(workspace, setup["project"], "work-items/defect-counts/"))
        assert counts.status_code == 200 and counts.data == {str(setup["item"].id): {"own": 2, "total": 2}}

        # a sub-work item's defects count for its parents too
        parent = Issue.objects.create(name="Feature", project=setup["project"], state=setup["item"].state)
        grandparent = Issue.objects.create(name="Epic", project=setup["project"], state=setup["item"].state)
        Issue.objects.filter(pk=parent.pk).update(parent=grandparent)
        Issue.objects.filter(pk=setup["item"].pk).update(parent=parent)
        counts = session_client.get(qa_url(workspace, setup["project"], "work-items/defect-counts/")).data
        assert counts[str(setup["item"].id)] == {"own": 2, "total": 2}
        assert counts[str(parent.id)] == {"own": 0, "total": 2}
        assert counts[str(grandparent.id)] == {"own": 0, "total": 2}

    @pytest.mark.django_db
    def test_refused_when_off_or_in_another_state(self, session_client, workspace, setup):
        assert raise_defect(session_client, workspace, setup).status_code == 400  # turned off
        turn_on(setup, [setup["todo"]])
        assert raise_defect(session_client, workspace, setup).status_code == 400  # in Code Review, not Todo
        turn_on(setup)  # no state chosen: every state
        assert raise_defect(session_client, workspace, setup).status_code == 201
        assert QaBug.objects.filter(source_issue=setup["item"]).count() == 1

    @pytest.mark.django_db
    def test_cases_must_be_of_the_chosen_service(self, session_client, workspace, setup):
        turn_on(setup)
        wrong = raise_defect(session_client, workspace, setup, case_ids=[str(setup["other_case"].id)])
        assert wrong.status_code == 400 and "case_ids" in wrong.data
        no_service = raise_defect(session_client, workspace, setup, service_id=None)
        assert no_service.status_code == 400 and "case_ids" in no_service.data
        assert not QaBug.objects.exists()

    @pytest.mark.django_db
    def test_a_parent_work_item_raises_them_on_its_sub_work_items(self, session_client, workspace, setup):
        turn_on(setup)
        Issue.objects.create(
            name="Bill total field", project=setup["project"], state=setup["review"], parent=setup["item"]
        )
        response = raise_defect(session_client, workspace, setup)
        assert response.status_code == 400 and "sub-work items" in response.data["error"]

    @pytest.mark.django_db
    def test_a_work_item_of_another_project_is_refused(self, session_client, workspace, setup, create_user):
        turn_on(setup)
        elsewhere = make_project(workspace, create_user, "OTH")
        state = State.objects.create(name="Todo", project=elsewhere, workspace=workspace, group="unstarted")
        foreign = Issue.objects.create(name="Not here", project=elsewhere, state=state)
        response = raise_defect(session_client, workspace, setup, source_issue_id=str(foreign.id))
        assert response.status_code == 400 and "source_issue_id" in response.data


def member(project, prefix):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}")
    WorkspaceMember.objects.create(workspace=project.workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
    return user


def assignee_ids(response):
    return {str(i) for i in QaBug.objects.get(pk=response.data["id"]).assignees.values_list("id", flat=True)}


@pytest.mark.contract
class TestWhoGetsANewDefect:
    @pytest.mark.django_db
    def test_from_a_work_item_its_developer(self, session_client, workspace, setup, create_user):
        turn_on(setup)
        project, item = setup["project"], setup["item"]
        developer = member(project, "dev")
        IssueAssignee.objects.create(issue=item, assignee=developer, project=project, workspace=workspace)
        # the reporter on it too (QA took it over): not them
        IssueAssignee.objects.create(issue=item, assignee=create_user, project=project, workspace=workspace)
        response = raise_defect(session_client, workspace, setup)
        assert response.status_code == 201, response.data
        assert assignee_ids(response) == {str(developer.id)}

    @pytest.mark.django_db
    def test_from_a_work_item_handed_to_qa_whoever_had_it_last(self, session_client, workspace, setup, create_user):
        turn_on(setup)
        project, item = setup["project"], setup["item"]
        developer = member(project, "dev")
        IssueAssignee.objects.create(issue=item, assignee=developer, project=project, workspace=workspace).delete()
        IssueAssignee.objects.create(issue=item, assignee=create_user, project=project, workspace=workspace)
        response = raise_defect(session_client, workspace, setup)
        assert assignee_ids(response) == {str(developer.id)}

    @pytest.mark.django_db
    def test_otherwise_the_teamspace_lead_and_a_choice_wins(self, session_client, workspace, setup):
        project = setup["project"]
        lead, chosen = member(project, "lead"), member(project, "picked")
        team = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        ProjectTeam.objects.create(project=project, name="Backend", global_team=team).leads.set([lead])
        body = {"service_id": str(setup["service"].id), "module_id": str(setup["service"].module_id),
                "name": "Crash on login", "priority": "high", "team_ids": [str(team.id)]}  # fmt: skip
        url = qa_url(workspace, project, "bugs/")
        response = session_client.post(url, body, format="json")
        assert response.status_code == 201, response.data
        assert assignee_ids(response) == {str(lead.id)}
        response = session_client.post(url, {**body, "assignee_ids": [str(chosen.id)]}, format="json")
        assert assignee_ids(response) == {str(chosen.id)}
