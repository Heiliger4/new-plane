"""
Add to defect: a defect raised from a work item, with the service's test cases it covers. Shown only when the project's
Issue tracker settings turn it on, and only in the states they choose.
"""

import pytest

from plane.db.models import Issue, QaBug, QaProjectSettings, State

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
    def test_a_work_item_of_another_project_is_refused(self, session_client, workspace, setup, create_user):
        turn_on(setup)
        elsewhere = make_project(workspace, create_user, "OTH")
        state = State.objects.create(name="Todo", project=elsewhere, workspace=workspace, group="unstarted")
        foreign = Issue.objects.create(name="Not here", project=elsewhere, state=state)
        response = raise_defect(session_client, workspace, setup, source_issue_id=str(foreign.id))
        assert response.status_code == 400 and "source_issue_id" in response.data
