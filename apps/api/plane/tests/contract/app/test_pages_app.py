"""Project pages through the app API: life cycle, locking, privacy, archive before delete, copies and roles."""

import base64
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import Page, Project, ProjectMember, ProjectPage, User, UserFavorite, WorkspaceMember


def member(workspace, project, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"m-{uid}@eaglelionsystems.com", username=f"m_{uid}", first_name="M")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Docs", identifier="DOC", workspace=workspace, created_by=create_user, page_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    owner = APIClient()
    owner.force_authenticate(user=create_user)
    return {
        "project": project,
        "owner": owner,
        "member": member(workspace, project),
        "guest": member(workspace, project, role=5),
        "outsider": member(workspace, None),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


def create(setup, client=None, **body):
    response = (client or setup["owner"]).post(
        f"{setup['base']}/pages/", {"name": "Runbook", "access": 0, **body}, format="json"
    )
    assert response.status_code == 201, response.data
    return response.data["id"]


@pytest.mark.contract
class TestLifeCycle:
    @pytest.mark.django_db
    def test_create_read_update_and_list(self, setup):
        owner, base = setup["owner"], setup["base"]
        page_id = create(setup, description_html="<p>Steps</p>")
        assert ProjectPage.objects.filter(page_id=page_id, project=setup["project"]).exists()
        assert owner.get(f"{base}/pages/{page_id}/").status_code == 200
        listed = owner.get(f"{base}/pages/")
        assert listed.status_code == 200 and str(page_id) in [str(p["id"]) for p in listed.data]
        assert owner.get(f"{base}/pages-summary/").status_code == 200
        renamed = owner.patch(f"{base}/pages/{page_id}/", {"name": "Runbook v2"}, format="json")
        assert renamed.status_code == 200, renamed.data
        assert Page.objects.get(pk=page_id).name == "Runbook v2"

    @pytest.mark.django_db
    def test_locked_pages_cannot_be_edited(self, setup):
        owner, base = setup["owner"], setup["base"]
        page_id = create(setup)
        assert owner.post(f"{base}/pages/{page_id}/lock/").status_code == 204
        assert owner.patch(f"{base}/pages/{page_id}/", {"name": "x"}, format="json").status_code == 400
        assert owner.delete(f"{base}/pages/{page_id}/lock/").status_code == 204
        assert owner.patch(f"{base}/pages/{page_id}/", {"name": "x"}, format="json").status_code == 200

    @pytest.mark.django_db
    def test_archive_before_delete(self, setup):
        owner, base = setup["owner"], setup["base"]
        page_id = create(setup)
        assert owner.delete(f"{base}/pages/{page_id}/").status_code == 400
        archived = owner.post(f"{base}/pages/{page_id}/archive/")
        assert archived.status_code == 200, archived.data
        # the content of an archived page is read-only
        frozen = owner.patch(f"{base}/pages/{page_id}/description/", {"description_html": "<p>x</p>"}, format="json")
        assert frozen.status_code == 400
        assert owner.delete(f"{base}/pages/{page_id}/archive/").status_code == 204
        assert owner.post(f"{base}/pages/{page_id}/archive/").status_code == 200
        assert owner.delete(f"{base}/pages/{page_id}/").status_code == 204
        assert not Page.objects.filter(pk=page_id).exists()

    @pytest.mark.django_db
    def test_description_and_versions(self, setup):
        owner, base = setup["owner"], setup["base"]
        page_id = create(setup)
        saved = owner.patch(
            f"{base}/pages/{page_id}/description/",
            {
                "description_binary": base64.b64encode(b"yjs-state").decode(),
                "description_html": "<p>Updated</p>",
            },
            format="json",
        )
        assert saved.status_code == 200, saved.data
        assert Page.objects.get(pk=page_id).description_html == "<p>Updated</p>"
        stream = owner.get(f"{base}/pages/{page_id}/description/")
        assert stream.status_code == 200
        assert b"".join(stream.streaming_content) == b"yjs-state"
        assert owner.get(f"{base}/pages/{page_id}/versions/").status_code == 200

    @pytest.mark.django_db
    def test_copies_and_favorites(self, setup):
        owner, base = setup["owner"], setup["base"]
        page_id = create(setup)
        copy = owner.post(f"{base}/pages/{page_id}/duplicate/")
        assert copy.status_code in (200, 201), copy.data
        assert Page.objects.get(pk=copy.data["id"]).name == "Runbook (Copy)"
        assert owner.post(f"{base}/favorite-pages/{page_id}/").status_code == 204
        assert UserFavorite.objects.filter(entity_identifier=page_id, entity_type="page").exists()
        assert owner.delete(f"{base}/favorite-pages/{page_id}/").status_code == 204


@pytest.mark.contract
class TestPrivacyAndRoles:
    @pytest.mark.django_db
    def test_private_pages_stay_private(self, setup):
        base = setup["base"]
        page_id = create(setup, access=1)
        assert setup["member"].get(f"{base}/pages/{page_id}/").status_code in (403, 404)
        assert str(page_id) not in [str(p["id"]) for p in setup["member"].get(f"{base}/pages/").data]
        assert setup["member"].post(f"{base}/pages/{page_id}/duplicate/").status_code in (403, 404)

    @pytest.mark.django_db
    def test_only_the_owner_changes_who_can_see_a_page(self, setup):
        base = setup["base"]
        page_id = create(setup)
        refused = setup["member"].post(f"{base}/pages/{page_id}/access/", {"access": 1}, format="json")
        assert refused.status_code in (400, 403)
        assert Page.objects.get(pk=page_id).access == 0
        assert setup["owner"].post(f"{base}/pages/{page_id}/access/", {"access": 1}, format="json").status_code == 204
        assert Page.objects.get(pk=page_id).access == 1

    @pytest.mark.django_db
    def test_members_cannot_archive_or_delete_someone_elses_page(self, setup):
        base = setup["base"]
        page_id = create(setup)
        assert setup["member"].post(f"{base}/pages/{page_id}/archive/").status_code == 400
        setup["owner"].post(f"{base}/pages/{page_id}/archive/")
        assert setup["member"].delete(f"{base}/pages/{page_id}/").status_code == 403
        assert Page.objects.filter(pk=page_id).exists()

    @pytest.mark.django_db
    def test_people_outside_the_project_see_nothing(self, setup):
        base = setup["base"]
        page_id = create(setup)
        assert setup["outsider"].get(f"{base}/pages/").status_code == 403
        assert setup["outsider"].get(f"{base}/pages/{page_id}/").status_code == 403
        assert setup["outsider"].post(f"{base}/pages/", {"name": "x"}, format="json").status_code == 403


@pytest.mark.contract
class TestCommits:
    """Saving while typing makes no version; a commit does, and only commits are in the history."""

    def history(self, setup, page_id):
        return setup["owner"].get(f"{setup['base']}/pages/{page_id}/versions/").data

    @pytest.mark.django_db
    def test_saving_makes_no_version(self, setup):
        page_id = create(setup)
        setup["owner"].patch(
            f"{setup['base']}/pages/{page_id}/description/",
            {"description_binary": base64.b64encode(b"x").decode(), "description_html": "<p>typing</p>"},
            format="json",
        )
        assert self.history(setup, page_id) == []

    @pytest.mark.django_db
    def test_a_commit_becomes_a_version_with_what_the_editor_shows(self, setup):
        page_id = create(setup)
        url = f"{setup['base']}/pages/{page_id}/versions/"
        first = setup["owner"].post(url, {"description_html": "<p>First draft</p>", "message": "draft"}, format="json")
        assert first.status_code == 201, first.data
        assert first.data["is_committed"] is True and first.data["message"] == "draft"
        history = self.history(setup, page_id)
        assert [v["id"] for v in history] == [first.data["id"]]
        detail = setup["owner"].get(f"{url}{first.data['id']}/")
        assert detail.data["description_html"] == "<p>First draft</p>"
        # nothing new since the last commit
        assert setup["owner"].post(url, {"description_html": "<p>First draft</p>"}, format="json").status_code == 400
        second = setup["owner"].post(url, {"description_html": "<p>Second</p>"}, format="json")
        assert second.status_code == 201
        assert [v["id"] for v in self.history(setup, page_id)] == [second.data["id"], first.data["id"]]

    @pytest.mark.django_db
    def test_committed_content_is_cleaned(self, setup):
        page_id = create(setup)
        url = f"{setup['base']}/pages/{page_id}/versions/"
        response = setup["owner"].post(
            url, {"description_html": '<p>Hi</p><script>alert(1)</script><img src=x onerror="alert(2)">'}, format="json"
        )
        if response.status_code == 201:
            stored = setup["owner"].get(f"{url}{response.data['id']}/").data["description_html"]
            assert "<script" not in stored and "onerror" not in stored
        else:
            assert response.status_code == 400

    @pytest.mark.django_db
    def test_without_editor_content_the_stored_page_is_committed(self, setup):
        page_id = create(setup, description_html="<p>Stored</p>")
        response = setup["owner"].post(f"{setup['base']}/pages/{page_id}/versions/", {}, format="json")
        assert response.status_code == 201
        detail = setup["owner"].get(f"{setup['base']}/pages/{page_id}/versions/{response.data['id']}/")
        assert detail.data["description_html"] == "<p>Stored</p>"

    @pytest.mark.django_db
    def test_only_people_who_can_edit_commit(self, setup):
        page_id = create(setup)
        url = f"{setup['base']}/pages/{page_id}/versions/"
        for who in ("guest", "outsider"):
            assert setup[who].post(url, {"description_html": "<p>x</p>"}, format="json").status_code in (403, 404)
        assert self.history(setup, page_id) == []

    @pytest.mark.django_db
    def test_old_automatic_versions_stay_out_of_the_history(self, setup):
        from plane.db.models import PageVersion

        page_id = create(setup)
        page = Page.objects.get(pk=page_id)
        old = PageVersion.objects.create(workspace=page.workspace, page=page, owned_by=page.owned_by)
        assert self.history(setup, page_id) == []
        assert setup["owner"].get(f"{setup['base']}/pages/{page_id}/versions/{old.id}/").status_code == 404

    @pytest.mark.django_db
    def test_a_copy_shows_up_in_the_list_and_icons_can_be_removed(self, setup):
        page_id = create(setup, logo_props={"in_use": "emoji", "emoji": {"value": "64"}})
        removed = setup["owner"].patch(f"{setup['base']}/pages/{page_id}/", {"logo_props": {}}, format="json")
        assert removed.status_code == 200 and Page.objects.get(pk=page_id).logo_props == {}
        copy = setup["owner"].post(f"{setup['base']}/pages/{page_id}/duplicate/")
        assert copy.status_code == 201
        assert [str(p) for p in copy.data["project_ids"]] == [
            str(setup["project"].id)
        ]  # the web app lists it from this


@pytest.mark.contract
class TestGuestsAndBadEdits:
    @pytest.mark.django_db
    def test_guests_see_project_pages_not_private_ones(self, setup):
        project_page = create(setup, name="Team runbook")
        private = create(setup, name="Salary notes", access=1)
        guest, base = setup["guest"], setup["base"]
        assert guest.get(f"{base}/pages/{uuid4()}/").status_code in (403, 404)  # refused, not a crash
        assert guest.get(f"{base}/pages/{project_page}/").status_code == 200
        assert guest.get(f"{base}/pages/{private}/").status_code in (400, 403, 404)
        listed = str(guest.get(f"{base}/pages/").data)
        assert "Team runbook" in listed and "Salary notes" not in listed

    @pytest.mark.django_db
    def test_a_parent_from_elsewhere_and_bad_data(self, setup):
        page_id = create(setup)
        url = f"{setup['base']}/pages/{page_id}/"
        assert setup["owner"].patch(url, {"parent": str(uuid4())}, format="json").status_code in (400, 404)


@pytest.mark.contract
class TestPageEdges:
    @pytest.mark.django_db
    def test_only_the_owner_changes_access(self, setup):
        owner, base = setup["owner"], setup["base"]
        page_id = create(setup, client=setup["member"])
        refused = owner.patch(f"{base}/pages/{page_id}/", {"access": 1}, format="json")
        assert refused.status_code == 400
        assert Page.objects.get(pk=page_id).access == 0
        made_private = setup["member"].patch(f"{base}/pages/{page_id}/", {"access": 1}, format="json")
        assert made_private.status_code == 200, made_private.data
        assert Page.objects.get(pk=page_id).access == 1

    @pytest.mark.django_db
    def test_missing_pages(self, setup):
        owner, base = setup["owner"], setup["base"]
        # a parent that isn't a page of the project
        page_id = create(setup)
        moved = owner.patch(f"{base}/pages/{page_id}/", {"parent": str(uuid4())}, format="json")
        assert moved.status_code == 400

    @pytest.mark.django_db
    def test_restoring_a_child_of_an_archived_page_detaches_it(self, setup):
        owner, base = setup["owner"], setup["base"]
        parent_id = create(setup)
        child_id = create(setup)
        Page.objects.filter(pk=child_id).update(parent_id=parent_id)
        assert owner.post(f"{base}/pages/{parent_id}/archive/").status_code == 200
        assert Page.objects.get(pk=child_id).archived_at is not None
        assert owner.delete(f"{base}/pages/{child_id}/archive/").status_code == 204
        child = Page.objects.get(pk=child_id)
        assert child.archived_at is None and child.parent_id is None

    @pytest.mark.django_db
    def test_members_delete_only_their_own_pages(self, setup):
        owner, base, member = setup["owner"], setup["base"], setup["member"]
        page_id = create(setup)
        assert owner.post(f"{base}/pages/{page_id}/archive/").status_code == 200
        assert member.delete(f"{base}/pages/{page_id}/").status_code == 403
        assert Page.objects.filter(pk=page_id).exists()

    @pytest.mark.django_db
    def test_guests_without_full_view_count_project_pages_not_private_ones(self, setup):
        setup["owner"].get(f"{setup['base']}/pages/")
        create(setup)
        create(setup, access=1)
        Project.objects.filter(pk=setup["project"].pk).update(guest_view_all_features=False)
        summary = setup["guest"].get(f"{setup['base']}/pages-summary/")
        assert summary.status_code == 200
        assert summary.data["public_pages"] == 1 and summary.data["private_pages"] == 0

    @pytest.mark.django_db
    def test_description_of_an_empty_page_and_of_a_locked_page(self, setup):
        owner, base = setup["owner"], setup["base"]
        page_id = create(setup)
        Page.objects.filter(pk=page_id).update(description_binary=None)
        empty = owner.get(f"{base}/pages/{page_id}/description/")
        assert empty.status_code == 200 and b"".join(empty.streaming_content) == b""
        assert owner.post(f"{base}/pages/{page_id}/lock/").status_code == 204
        locked = owner.patch(f"{base}/pages/{page_id}/description/", {"description_html": "<p>x</p>"}, format="json")
        assert locked.status_code == 400 and locked.data["error_message"] == "PAGE_LOCKED"

    @pytest.mark.django_db
    def test_a_private_page_is_copied_only_by_its_owner(self, setup):
        base = setup["base"]
        page_id = create(setup, access=1)
        # an admin who doesn't own it still can't copy it
        ProjectMember.objects.filter(project=setup["project"], role=15).update(role=20)
        assert setup["member"].post(f"{base}/pages/{page_id}/duplicate/").status_code == 403
        assert Page.objects.filter(name__endswith="(Copy)").count() == 0
