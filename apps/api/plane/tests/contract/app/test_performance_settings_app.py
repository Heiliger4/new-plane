"""
Performance: KPI definitions, levels and rewards, point rules, flags and award pictures. Admins configure; scores are
shared with everyone in the workspace except guests, who see only their own.
"""

from datetime import date
from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    AwardImage,
    DeveloperPointLedger,
    KPIDefinition,
    KPIEvaluation,
    KPIPerformanceLevel,
    UnderperformanceFlag,
    User,
    WorkspaceMember,
)


def person(workspace, role):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"pf-{uid}@eaglelionsystems.com", username=f"pf_{uid}", first_name="P", display_name=uid
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    member_user, member = person(workspace, 15)
    guest_user, guest = person(workspace, 5)
    return {
        "workspace": workspace,
        "admin_user": create_user,
        "admin": admin,
        "member_user": member_user,
        "member": member,
        "guest_user": guest_user,
        "guest": guest,
        "base": f"/api/workspaces/{workspace.slug}/performance",
    }


def evaluation(setup, developer, score=40.0):
    kpi = KPIDefinition.objects.get_or_create(
        workspace=setup["workspace"], code="VOL", defaults={"name": "Volume", "metric_type": "TASK_COUNT"}
    )[0]
    return KPIEvaluation.objects.create(
        workspace=setup["workspace"],
        developer=developer,
        kpi=kpi,
        metric_type="TASK_COUNT",
        period_start=date(2026, 10, 1),
        period_end=date(2026, 10, 31),
        score=score,
    )


@pytest.mark.contract
class TestConfiguration:
    @pytest.mark.django_db
    def test_settings(self, setup):
        url = f"{setup['base']}/settings/"
        read = setup["member"].get(url)
        assert read.status_code == 200 and read.data["is_admin"] is False
        assert setup["admin"].get(url).data["is_admin"] is True
        changed = setup["admin"].patch(url, {"leaderboard_size": 5, "bug_label_names": [" bug ", ""]}, format="json")
        assert changed.status_code == 200 and changed.data["bug_label_names"] == ["bug"]
        assert setup["admin"].patch(url, {"leaderboard_size": 7}, format="json").status_code == 400
        assert setup["admin"].patch(url, {"award_display_count": 1}, format="json").status_code == 400
        assert setup["member"].patch(url, {"leaderboard_size": 3}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_kpis_levels_and_rewards(self, setup):
        admin, base = setup["admin"], setup["base"]
        kpi = admin.post(
            f"{base}/kpis/",
            {"name": "Volume", "code": "vol x", "metric_type": "TASK_COUNT", "target_value": 10},
            format="json",
        )
        assert kpi.status_code == 201, kpi.data
        assert kpi.data["code"] == "VOL_X"
        kpi_id = kpi.data["id"]
        assert (
            admin.post(
                f"{base}/kpis/", {"name": "Again", "code": "VOL_X", "metric_type": "TASK_COUNT"}, format="json"
            ).status_code
            == 400
        )
        assert (
            admin.post(
                f"{base}/kpis/",
                {"name": "Neg", "code": "NEG", "metric_type": "TASK_COUNT", "target_value": -1},
                format="json",
            ).status_code
            == 400
        )

        level = admin.post(
            f"{base}/kpis/{kpi_id}/levels/", {"name": "Great", "min_score": 80, "max_score": 100}, format="json"
        )
        assert level.status_code == 201, level.data
        level_id = level.data["id"]
        bad = admin.post(
            f"{base}/kpis/{kpi_id}/levels/", {"name": "x", "min_score": 50, "max_score": 10}, format="json"
        )
        assert bad.status_code == 400
        reward = admin.post(
            f"{base}/levels/{level_id}/rewards/", {"reward_type": "POINTS", "reward_value": "50"}, format="json"
        )
        assert reward.status_code == 201, reward.data

        listed = setup["member"].get(f"{base}/kpis/")
        assert listed.status_code == 200 and listed.data[0]["levels"][0]["rewards"][0]["reward_value"] == "50"
        assert setup["member"].get(f"{base}/kpis/{kpi_id}/").status_code == 200

        assert admin.patch(f"{base}/kpis/{kpi_id}/", {"name": "Throughput"}, format="json").status_code == 200
        assert (
            admin.patch(f"{base}/kpis/{kpi_id}/levels/{level_id}/", {"name": "Top"}, format="json").status_code == 200
        )
        reward_url = f"{base}/levels/{level_id}/rewards/{reward.data['id']}/"
        assert admin.patch(reward_url, {"reward_value": "75"}, format="json").status_code == 200
        assert admin.delete(reward_url).status_code == 204
        assert admin.delete(f"{base}/kpis/{kpi_id}/levels/{level_id}/").status_code == 204
        assert admin.delete(f"{base}/kpis/{kpi_id}/").status_code == 204
        assert not KPIDefinition.objects.filter(pk=kpi_id).exists()

    @pytest.mark.django_db
    def test_only_admins_configure(self, setup):
        base = setup["base"]
        for who in ("member", "guest"):
            client = setup[who]
            body = {"name": "x", "code": f"C{who}", "metric_type": "TASK_COUNT"}
            assert client.post(f"{base}/kpis/", body, format="json").status_code == 403
            assert client.post(f"{base}/point-rules/", {"name": "x"}, format="json").status_code == 403
            assert client.post(f"{base}/award-images/", {"title": "x"}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_point_rules(self, setup):
        admin, url = setup["admin"], f"{setup['base']}/point-rules/"
        rule = admin.post(
            url, {"name": "Early", "trigger_event": "TASK_COMPLETED_EARLY", "points_delta": 5}, format="json"
        )
        assert rule.status_code == 201, rule.data
        assert setup["member"].get(url).status_code == 200
        assert admin.patch(f"{url}{rule.data['id']}/", {"points_delta": 8}, format="json").status_code == 200
        assert admin.delete(f"{url}{rule.data['id']}/").status_code == 204

    @pytest.mark.django_db
    def test_outsiders_see_nothing(self, setup):
        uid = uuid4().hex[:6]
        stranger = User.objects.create(email=f"s-{uid}@x.test", username=f"s_{uid}")
        client = APIClient()
        client.force_authenticate(user=stranger)
        for path in ("settings/", "kpis/", "evaluations/", "point-ledger/", "leaderboard/", "award-images/"):
            assert client.get(f"{setup['base']}/{path}").status_code == 403, path


@pytest.mark.contract
class TestScores:
    @pytest.mark.django_db
    def test_members_see_everyones_scores_guests_only_their_own(self, setup):
        evaluation(setup, setup["admin_user"])
        evaluation(setup, setup["member_user"])
        evaluation(setup, setup["guest_user"])
        for user_key, client_key in (("member_user", "member"),):
            assert len(setup[client_key].get(f"{setup['base']}/evaluations/").data) == 3
        mine = setup["guest"].get(f"{setup['base']}/evaluations/")
        assert [row["developer"] for row in mine.data] == [setup["guest_user"].id]
        # asking for someone else's scores gives a guest nothing
        theirs = setup["guest"].get(f"{setup['base']}/evaluations/", {"developer_id": str(setup["member_user"].id)})
        assert theirs.data == []
        filtered = setup["admin"].get(
            f"{setup['base']}/evaluations/", {"developer_id": str(setup["member_user"].id), "month": "2026-10"}
        )
        assert len(filtered.data) == 1

    @pytest.mark.django_db
    def test_point_ledger(self, setup):
        for user in (setup["member_user"], setup["guest_user"]):
            DeveloperPointLedger.objects.create(
                workspace=setup["workspace"],
                developer=user,
                trigger_event="TASK_COMPLETED_EARLY",
                points_awarded=5,
                reason="early",
                dedupe_key=uuid4().hex,
            )
        assert len(setup["member"].get(f"{setup['base']}/point-ledger/").data) == 2
        guest_view = setup["guest"].get(f"{setup['base']}/point-ledger/")
        assert len(guest_view.data) == 1
        month = setup["admin"].get(f"{setup['base']}/point-ledger/", {"month": "2026-10"})
        assert month.status_code == 200

    @pytest.mark.django_db
    def test_leaderboard_is_for_members(self, setup):
        url = f"{setup['base']}/leaderboard/"
        response = setup["member"].get(url, {"month": "2026-10", "limit": "500"})
        assert response.status_code == 200 and response.data["month"] == "2026-10-01"
        assert setup["member"].get(url, {"limit": "lots"}).status_code == 200
        assert setup["guest"].get(url).status_code == 403

    @pytest.mark.django_db
    def test_employee_of_the_month(self, setup):
        url = f"{setup['base']}/employee-of-the-month/"
        for who in ("admin", "member", "guest"):
            assert setup[who].get(url).status_code == 200


@pytest.mark.contract
class TestFlags:
    @pytest.mark.django_db
    def test_admins_see_all_leads_see_theirs(self, setup):
        lead_user, lead = person(setup["workspace"], 15)
        mine = UnderperformanceFlag.objects.create(
            workspace=setup["workspace"],
            developer=setup["member_user"],
            team_lead=lead_user,
            evaluation=evaluation(setup, setup["member_user"]),
        )
        UnderperformanceFlag.objects.create(
            workspace=setup["workspace"],
            developer=setup["admin_user"],
            evaluation=evaluation(setup, setup["admin_user"], score=10),
        )
        assert len(setup["admin"].get(f"{setup['base']}/flags/").data) == 2
        # a project or teamspace lead (or a reviewer) only sees flags addressed to them
        with mock.patch("plane.app.views.performance.helpers.is_any_lead_or_admin", return_value=True):
            assert [str(row["id"]) for row in lead.get(f"{setup['base']}/flags/").data] == [str(mine.id)]
            moved = lead.patch(
                f"{setup['base']}/flags/{mine.id}/",
                {"status": "resolved", "team_lead": str(setup["admin_user"].id)},
                format="json",
            )
        assert moved.status_code == 200, moved.data
        mine.refresh_from_db()
        assert mine.status == "resolved" and mine.resolved_at is not None
        assert mine.team_lead_id == lead_user.id  # only admins reassign
        reopened = setup["admin"].patch(f"{setup['base']}/flags/{mine.id}/", {"status": "active"}, format="json")
        assert reopened.status_code == 200
        mine.refresh_from_db()
        assert mine.resolved_at is None
        assert setup["admin"].get(f"{setup['base']}/flags/", {"status": "active"}).status_code == 200
        assert setup["guest"].get(f"{setup['base']}/flags/").status_code == 403


@pytest.mark.contract
class TestAwardPictures:
    @pytest.mark.django_db
    def test_upload_finish_show_and_remove(self, setup):
        storage = mock.MagicMock()
        storage.generate_presigned_post.return_value = {"url": "https://files.test/u"}
        storage.generate_presigned_url.return_value = "https://files.test/signed"
        with mock.patch("plane.app.views.performance.workspace.S3Storage", return_value=storage):
            created = setup["admin"].post(
                f"{setup['base']}/award-images/",
                {"title": "Gold", "name": "gold.png", "type": "image/png", "size": 100},
                format="json",
            )
            assert created.status_code == 201, created.data
            image_id = created.data["award_image"]["id"]
            assert created.data["upload_data"]["url"] == "https://files.test/u"
            file_url = f"{setup['base']}/award-images/{image_id}/image/"
            assert setup["member"].get(file_url).status_code == 404  # not uploaded yet
            done = setup["admin"].patch(
                f"{setup['base']}/award-images/{image_id}/", {"is_uploaded": True}, format="json"
            )
            assert done.status_code == 200 and done.data["is_active"] is True
            shown = setup["member"].get(file_url)
            assert shown.status_code == 302 and shown["Location"] == "https://files.test/signed"
        assert len(setup["member"].get(f"{setup['base']}/award-images/").data) == 1
        assert setup["admin"].delete(f"{setup['base']}/award-images/{image_id}/").status_code == 204
        assert not AwardImage.objects.filter(pk=image_id).exists()

    @pytest.mark.django_db
    def test_pictures_by_link_and_bad_uploads(self, setup):
        url = f"{setup['base']}/award-images/"
        linked = setup["admin"].post(
            url, {"title": "Cup", "image_url": "https://img.example.com/cup.png"}, format="json"
        )
        assert linked.status_code == 201
        file_url = f"{url}{linked.data['award_image']['id']}/image/"
        assert setup["member"].get(file_url)["Location"] == "https://img.example.com/cup.png"
        assert setup["admin"].post(url, {"title": "Nothing"}, format="json").status_code == 400
        bad_type = setup["admin"].post(url, {"title": "x", "name": "x.svg", "type": "image/svg+xml"}, format="json")
        assert bad_type.status_code == 400
        assert KPIPerformanceLevel.objects.count() == 0
