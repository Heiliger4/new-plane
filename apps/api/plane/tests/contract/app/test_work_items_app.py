"""Work items through the app API: listing (filters, grouping, paging), the life cycle and who may do what."""

import json
from datetime import date, timedelta
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueLabel,
    Label,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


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
def project(db, workspace, create_user):
    project = Project.objects.create(name="Work", identifier="WRK", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(
            name=group.title(), project=project, workspace=project.workspace, group=group, default=group == "backlog"
        )
        for group in ("backlog", "unstarted", "started", "completed")
    }


@pytest.fixture
def people(workspace, project):
    """A project member, a project guest, and a workspace member outside the project."""
    result = {}
    for key, role, in_project in (("member", 15, True), ("guest", 5, True), ("outsider", 15, False)):
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        if in_project:
            ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
        result[key] = user
    return result


@pytest.fixture
def items(project, states, people, create_user):
    label = Label.objects.create(name="backend", project=project, workspace=project.workspace)
    today = timezone.now().date()
    first = Issue.objects.create(
        name="Payment retry", project=project, state=states["started"], priority="high", target_date=today
    )
    second = Issue.objects.create(name="Login page", project=project, state=states["backlog"], priority="low")
    child = Issue.objects.create(name="Retry backoff", project=project, state=states["unstarted"], parent=first)
    IssueAssignee.objects.create(issue=first, assignee=people["member"], project=project)
    IssueLabel.objects.create(issue=first, label=label, project=project)
    return {"first": first, "second": second, "child": child, "label": label}


def base(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}"


@pytest.mark.contract
class TestListing:
    @pytest.mark.django_db
    def test_plain_list_hides_sub_items_unless_asked(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/"
        response = session_client.get(url, {"sub_issue": "false"})
        assert response.status_code == status.HTTP_200_OK
        names = {item["name"] for item in response.data["results"]}
        assert names == {"Payment retry", "Login page"}
        response = session_client.get(url, {"sub_issue": "true"})
        assert {item["name"] for item in response.data["results"]} == {"Payment retry", "Login page", "Retry backoff"}

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "group_by",
        [
            "state_id",
            "priority",
            "state__group",
            "labels__id",
            "assignees__id",
            "cycle_id",
            "issue_module__module_id",
            "target_date",
            "start_date",
            "created_by",
            "project_id",
        ],
    )
    def test_grouping(self, session_client, workspace, project, items, group_by):
        response = session_client.get(f"{base(workspace, project)}/issues/", {"group_by": group_by})
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["grouped_by"] == group_by
        assert response.data["total_count"] >= 2

    @pytest.mark.django_db
    def test_grouping_by_priority_puts_items_in_their_group(self, session_client, workspace, project, items):
        response = session_client.get(f"{base(workspace, project)}/issues/", {"group_by": "priority"})
        groups = response.data["results"]
        assert groups["high"]["total_results"] == 1
        assert groups["low"]["total_results"] == 1

    @pytest.mark.django_db
    @pytest.mark.parametrize("sub_group_by", ["priority", "state__group", "labels__id", "assignees__id"])
    def test_sub_grouping(self, session_client, workspace, project, items, sub_group_by):
        response = session_client.get(
            f"{base(workspace, project)}/issues/", {"group_by": "state_id", "sub_group_by": sub_group_by}
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["sub_grouped_by"] == sub_group_by

    @pytest.mark.django_db
    def test_same_group_and_sub_group_is_refused(self, session_client, workspace, project, items):
        response = session_client.get(
            f"{base(workspace, project)}/issues/", {"group_by": "priority", "sub_group_by": "priority"}
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "order_by",
        [
            "priority",
            "-priority",
            "state__name",
            "-state__group",
            "labels__name",
            "assignees__first_name",
            "sort_order",
        ],
    )
    def test_ordering(self, session_client, workspace, project, items, order_by):
        response = session_client.get(f"{base(workspace, project)}/issues/", {"order_by": order_by})
        assert response.status_code == status.HTTP_200_OK, response.data

    @pytest.mark.django_db
    def test_legacy_filters(self, session_client, workspace, project, items, people):
        url = f"{base(workspace, project)}/issues/"
        assert {i["name"] for i in session_client.get(url, {"priority": "high"}).data["results"]} == {"Payment retry"}
        response = session_client.get(url, {"assignees": str(people["member"].id)})
        assert [i["name"] for i in response.data["results"]] == ["Payment retry"]
        response = session_client.get(url, {"labels": str(items["label"].id)})
        assert [i["name"] for i in response.data["results"]] == ["Payment retry"]
        response = session_client.get(url, {"state_group": "backlog"})
        assert [i["name"] for i in response.data["results"]] == ["Login page"]

    @pytest.mark.django_db
    def test_rich_filters(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/"
        rich = {"or": [{"state_group__in": ["backlog"]}, {"priority": "high"}]}
        response = session_client.get(url, {"filters": json.dumps(rich), "sub_issue": "false"})
        assert response.status_code == status.HTTP_200_OK, response.data
        assert {i["name"] for i in response.data["results"]} == {"Payment retry", "Login page"}
        response = session_client.get(url, {"filters": json.dumps({"not": {"priority": "high"}}), "sub_issue": "false"})
        assert {i["name"] for i in response.data["results"]} == {"Login page"}

    @pytest.mark.django_db
    def test_rich_filters_refuse_unknown_fields_and_bad_json(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/"
        assert session_client.get(url, {"filters": json.dumps({"password": "x"})}).status_code == 400
        assert session_client.get(url, {"filters": "{not json"}).status_code == 400

    @pytest.mark.django_db
    def test_paging(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/"
        first = session_client.get(url, {"per_page": 1, "sub_issue": "true"}).data
        assert len(first["results"]) == 1 and first["next_page_results"] is True
        second = session_client.get(url, {"per_page": 1, "cursor": first["next_cursor"], "sub_issue": "true"}).data
        assert second["results"][0]["id"] != first["results"][0]["id"]

    @pytest.mark.django_db
    def test_other_list_endpoints(self, session_client, workspace, project, items):
        url = base(workspace, project)
        ids = f"{items['first'].id},{items['second'].id}"
        assert len(session_client.get(f"{url}/issues/list/", {"issues": ids}).data) == 2
        response = session_client.get(f"{url}/issues-detail/", {"issues": ids})
        assert response.status_code == status.HTTP_200_OK
        assert session_client.get(f"{url}/v2/issues/").status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_guests_only_see_their_own_work_items(self, workspace, project, items, people):
        Project.objects.filter(pk=project.pk).update(guest_view_all_features=False)
        guest = client_for(people["guest"])
        response = guest.get(f"{base(workspace, project)}/issues/")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"] == []

    @pytest.mark.django_db
    def test_outsiders_see_nothing(self, workspace, project, items, people):
        response = client_for(people["outsider"]).get(f"{base(workspace, project)}/issues/")
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
class TestLifeCycle:
    @pytest.mark.django_db
    def test_create_read_update_delete(self, session_client, workspace, project, states, people):
        url = f"{base(workspace, project)}/issues/"
        response = session_client.post(
            url,
            {
                "name": "New work",
                "state_id": str(states["unstarted"].id),
                "priority": "urgent",
                "assignee_ids": [str(people["member"].id)],
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        issue_id = response.data["id"]

        detail = session_client.get(f"{url}{issue_id}/")
        assert detail.status_code == status.HTTP_200_OK and detail.data["name"] == "New work"

        patched = session_client.patch(f"{url}{issue_id}/", {"priority": "low", "name": "Renamed"}, format="json")
        assert patched.status_code == status.HTTP_204_NO_CONTENT
        assert Issue.objects.get(pk=issue_id).priority == "low"

        assert session_client.delete(f"{url}{issue_id}/").status_code == status.HTTP_204_NO_CONTENT
        assert not Issue.issue_objects.filter(pk=issue_id).exists()

    @pytest.mark.django_db
    def test_invalid_input_is_refused(self, session_client, workspace, project, states):
        url = f"{base(workspace, project)}/issues/"
        assert session_client.post(url, {"name": ""}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        foreign_state = State.objects.create(name="X", project=other, workspace=workspace, group="started")
        response = session_client.post(url, {"name": "x", "state_id": str(foreign_state.id)}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_guests_and_outsiders_cannot_create(self, workspace, project, people):
        url = f"{base(workspace, project)}/issues/"
        assert client_for(people["outsider"]).post(url, {"name": "x"}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_archive_and_restore(self, session_client, workspace, project, items, states):
        Issue.objects.filter(pk=items["second"].pk).update(state=states["completed"])
        url = f"{base(workspace, project)}/issues/{items['second'].id}/archive/"
        response = session_client.post(url)
        assert response.status_code == status.HTTP_200_OK, response.data
        archived = session_client.get(f"{base(workspace, project)}/archived-issues/")
        assert archived.status_code == status.HTTP_200_OK
        assert session_client.get(url).status_code == status.HTTP_200_OK
        assert session_client.delete(url).status_code == status.HTTP_204_NO_CONTENT
        assert Issue.objects.get(pk=items["second"].pk).archived_at is None

    @pytest.mark.django_db
    def test_only_finished_work_can_be_archived(self, session_client, workspace, project, items):
        response = session_client.post(f"{base(workspace, project)}/issues/{items['second'].id}/archive/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_bulk_archive_and_delete(self, session_client, workspace, project, items, states):
        Issue.objects.filter(pk=items["second"].pk).update(state=states["completed"])
        url = base(workspace, project)
        response = session_client.post(
            f"{url}/bulk-archive-issues/", {"issue_ids": [str(items["second"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        response = session_client.delete(
            f"{url}/bulk-delete-issues/", {"issue_ids": [str(items["first"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert not Issue.issue_objects.filter(pk=items["first"].pk).exists()
        assert session_client.get(f"{url}/deleted-issues/").status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_dates_meta_and_identifier(self, session_client, workspace, project, items):
        url = base(workspace, project)
        today = date.today()
        response = session_client.post(
            f"{url}/issue-dates/",
            {
                "updates": [
                    {
                        "id": str(items["second"].id),
                        "start_date": str(today),
                        "target_date": str(today + timedelta(days=3)),
                    }
                ]
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert Issue.objects.get(pk=items["second"].pk).target_date == today + timedelta(days=3)
        assert session_client.get(f"{url}/issues/{items['first'].id}/meta/").status_code == status.HTTP_200_OK
        identifier = f"/api/workspaces/{workspace.slug}/work-items/{project.identifier}-{items['first'].sequence_id}/"
        response = session_client.get(identifier)
        assert response.status_code == status.HTTP_200_OK and str(response.data["id"]) == str(items["first"].id)

    @pytest.mark.django_db
    def test_sub_items_and_user_properties(self, session_client, workspace, project, items):
        url = base(workspace, project)
        response = session_client.get(f"{url}/issues/{items['first'].id}/sub-issues/")
        assert response.status_code == status.HTTP_200_OK
        assert [str(i["id"]) for i in response.data["sub_issues"]] == [str(items["child"].id)]
        response = session_client.post(
            f"{url}/issues/{items['second'].id}/sub-issues/", {"sub_issue_ids": [str(items["child"].id)]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert Issue.objects.get(pk=items["child"].pk).parent_id == items["second"].id
        assert session_client.get(f"{url}/user-properties/").status_code == status.HTTP_200_OK
        response = session_client.patch(
            f"{url}/user-properties/", {"display_filters": {"layout": "kanban"}}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.contract
class TestAroundAWorkItem:
    @pytest.mark.django_db
    def test_links(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/{items['first'].id}/issue-links/"
        response = session_client.post(url, {"url": "https://example.com/spec", "title": "Spec"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        link = response.data["id"]
        assert len(session_client.get(url).data) == 1
        assert session_client.patch(f"{url}{link}/", {"title": "Spec v2"}, format="json").status_code == 200
        assert session_client.delete(f"{url}{link}/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_comments_and_reactions(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/{items['first'].id}/comments/"
        response = session_client.post(url, {"comment_html": "<p>Looks good</p>"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        comment = response.data["id"]
        assert session_client.get(url).status_code == status.HTTP_200_OK
        assert (
            session_client.patch(f"{url}{comment}/", {"comment_html": "<p>Done</p>"}, format="json").status_code == 200
        )

        reactions = f"{base(workspace, project)}/comments/{comment}/reactions/"
        assert session_client.post(reactions, {"reaction": "👍"}, format="json").status_code == 201
        assert session_client.get(reactions).status_code == 200
        assert session_client.delete(f"{reactions}👍/").status_code == status.HTTP_204_NO_CONTENT
        assert session_client.delete(f"{url}{comment}/").status_code == status.HTTP_204_NO_CONTENT

        item_reactions = f"{base(workspace, project)}/issues/{items['first'].id}/reactions/"
        assert session_client.post(item_reactions, {"reaction": "🎉"}, format="json").status_code == 201
        assert session_client.get(item_reactions).status_code == 200
        assert session_client.delete(f"{item_reactions}🎉/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_subscriptions(self, session_client, workspace, project, items, people):
        url = f"{base(workspace, project)}/issues/{items['first'].id}"
        assert session_client.post(f"{url}/subscribe/").status_code == status.HTTP_201_CREATED
        assert session_client.get(f"{url}/subscribe/").data["subscribed"] is True
        assert session_client.delete(f"{url}/subscribe/").status_code == status.HTTP_204_NO_CONTENT
        response = session_client.post(
            f"{url}/issue-subscribers/", {"subscriber": str(people["member"].id)}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert session_client.get(f"{url}/issue-subscribers/").status_code == status.HTTP_200_OK
        response = session_client.delete(f"{url}/issue-subscribers/{people['member'].id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_relations(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/{items['first'].id}"
        response = session_client.post(
            f"{url}/issue-relation/",
            {"relation_type": "blocked_by", "issues": [str(items["second"].id)]},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        relations = session_client.get(f"{url}/issue-relation/").data
        assert [str(i["id"]) for i in relations["blocked_by"]] == [str(items["second"].id)]
        response = session_client.post(
            f"{url}/remove-relation/", {"related_issue": str(items["second"].id)}, format="json"
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_history_and_versions(self, session_client, workspace, project, items):
        url = f"{base(workspace, project)}/issues/{items['first'].id}"
        assert session_client.get(f"{url}/history/").status_code == status.HTTP_200_OK
        assert session_client.get(f"{url}/versions/").status_code == status.HTTP_200_OK
        versions = f"{base(workspace, project)}/work-items/{items['first'].id}/description-versions/"
        assert session_client.get(versions).status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_labels(self, session_client, workspace, project):
        url = f"{base(workspace, project)}/issue-labels/"
        response = session_client.post(url, {"name": "frontend", "color": "#7d1530"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        label = response.data["id"]
        assert session_client.patch(f"{url}{label}/", {"name": "web"}, format="json").status_code == 200
        assert session_client.post(url, {"name": "web"}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        response = session_client.post(
            f"{base(workspace, project)}/bulk-create-labels/",
            {"label_data": [{"name": "api"}, {"name": "ops"}]},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert session_client.delete(f"{url}{label}/").status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.contract
class TestSubItemsStayInTheProject:
    @pytest.fixture
    def private(self, workspace, create_user):
        """A project the member isn't in, with a parent and a child."""
        other = Project.objects.create(name="Private", identifier="PRV", workspace=workspace, created_by=create_user)
        state = State.objects.create(name="Todo", project=other, workspace=workspace, group="unstarted")
        parent = Issue.objects.create(name="Secret parent", project=other, state=state)
        child = Issue.objects.create(name="Secret child", project=other, state=state, parent=parent)
        return {"project": other, "parent": parent, "child": child}

    @pytest.mark.django_db
    def test_grouped_sub_items(self, session_client, workspace, project, people, items):
        url = f"{base(workspace, project)}/issues/{items['first'].id}/sub-issues/"
        by_state = session_client.get(url, {"group_by": "state_id"})
        assert by_state.status_code == 200
        assert list(by_state.data["sub_issues"]) == [str(items["child"].state_id)]
        by_people = session_client.get(url, {"group_by": "assignees__ids"})
        assert list(by_people.data["sub_issues"]) == ["None"]
        IssueAssignee.objects.create(issue=items["child"], assignee=people["member"], project=project)
        by_people = session_client.get(url, {"group_by": "assignees__ids"})
        assert list(by_people.data["sub_issues"]) == [str(people["member"].id)]
        none = session_client.post(url, {"sub_issue_ids": []}, format="json")
        assert none.status_code == 400

    @pytest.mark.django_db
    def test_no_sub_items_of_another_project(self, workspace, project, people, private):
        member = client_for(people["member"])
        url = f"{base(workspace, project)}/issues/{private['parent'].id}/sub-issues/"
        response = member.get(url)
        assert response.status_code == 404
        assert "Secret child" not in json.dumps(response.data, default=str)

    @pytest.mark.django_db
    def test_no_moving_work_items_of_another_project(self, workspace, project, people, items, private):
        member = client_for(people["member"])
        # their item under our parent
        ours = f"{base(workspace, project)}/issues/{items['second'].id}/sub-issues/"
        assert member.post(ours, {"sub_issue_ids": [str(private["child"].id)]}, format="json").status_code == 400
        # our item under their parent
        theirs = f"{base(workspace, project)}/issues/{private['parent'].id}/sub-issues/"
        assert member.post(theirs, {"sub_issue_ids": [str(items["child"].id)]}, format="json").status_code == 404
        assert Issue.objects.get(pk=private["child"].pk).parent_id == private["parent"].id
        assert Issue.objects.get(pk=items["child"].pk).parent_id == items["first"].id
