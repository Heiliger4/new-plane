"""Editing your own profile: names and pictures can change, account state set by the server can't."""

from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import FileAsset, User

URL = "/api/users/me/"


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    cache.clear()
    yield
    cache.clear()


def person():
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"pf-{uid}@eaglelionsystems.com", username=f"pf_{uid}", first_name="Pat")
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


def image(user, entity_type):
    return FileAsset.objects.create(
        attributes={"name": "me.png"}, asset=f"{uuid4().hex}.png", user=user, entity_type=entity_type
    )


@pytest.mark.contract
class TestProfileUpdate:
    @pytest.mark.django_db
    def test_names_and_pictures(self, db):
        user, client = person()
        changed = client.patch(
            URL, {"first_name": "Patricia", "last_name": "Lee", "user_timezone": "Africa/Addis_Ababa"}, format="json"
        )
        assert changed.status_code == 200, changed.data
        avatar, cover = image(user, "USER_AVATAR"), image(user, "USER_COVER")
        assert (
            client.patch(
                URL, {"avatar_asset": str(avatar.id), "cover_image_asset": str(cover.id)}, format="json"
            ).status_code
            == 200
        )
        own_path = f"/api/assets/v2/static/{cover.id}/"
        assert client.patch(URL, {"cover_image": own_path}, format="json").status_code == 200
        assert client.patch(URL, {"cover_image": "https://images.example.com/c.jpg"}, format="json").status_code == 200
        assert client.patch(URL, {"cover_image_asset": None, "cover_image": None}, format="json").status_code == 200
        user.refresh_from_db()
        assert user.first_name == "Patricia" and user.avatar_asset_id == avatar.id and user.cover_image_asset_id is None

    @pytest.mark.django_db
    def test_bad_names_and_pictures_are_refused(self, db):
        user, client = person()
        other, _ = person()
        assert client.patch(URL, {"first_name": "Visit evil.example.com"}, format="json").status_code == 400
        assert client.patch(URL, {"last_name": "https://evil.example.com"}, format="json").status_code == 400
        assert client.patch(URL, {"cover_image": "javascript:alert(1)"}, format="json").status_code == 400
        # someone else's picture, or a file that isn't a profile picture
        theirs = image(other, "USER_AVATAR")
        attachment = image(user, "ISSUE_ATTACHMENT")
        assert client.patch(URL, {"avatar_asset": str(theirs.id)}, format="json").status_code == 400
        assert client.patch(URL, {"avatar_asset": str(attachment.id)}, format="json").status_code == 400
        assert (
            client.patch(URL, {"cover_image_asset": str(image(user, "USER_AVATAR").id)}, format="json").status_code
            == 400
        )
        user.refresh_from_db()
        assert user.first_name == "Pat" and user.avatar_asset_id is None

    @pytest.mark.django_db
    def test_account_state_stays_as_the_server_set_it(self, db):
        user, client = person()
        joined = user.date_joined
        response = client.patch(
            URL,
            {
                "date_joined": "2001-01-01T00:00:00Z",
                "is_password_expired": True,
                "is_password_reset_required": True,
                "is_password_change_required": True,
                "bot_type": "WORKSPACE_SEED",
                "is_email_valid": True,
                "masked_at": "2026-01-01T00:00:00Z",
                "is_staff": True,
                "is_superuser": True,
                "email": "taken-over@example.com",
            },
            format="json",
        )
        assert response.status_code == 200
        user.refresh_from_db()
        assert user.date_joined == joined
        assert not (user.is_password_expired or user.is_password_reset_required or user.is_password_change_required)
        assert user.bot_type is None and user.masked_at is None and not user.is_email_valid
        assert not (user.is_staff or user.is_superuser) and user.email.startswith("pf-")
