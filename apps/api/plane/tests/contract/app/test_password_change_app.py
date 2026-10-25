"""Changing your password and setting the first one: old one checked, weak ones refused, other devices signed out."""

from uuid import uuid4

import pytest
from django.core.cache import cache
from django.test import Client

from plane.db.models import User

OLD = "Old-Granite-Lantern-42"
NEW = "New-Copper-Harbor-97!"


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    cache.clear()
    yield
    cache.clear()


def signed_in(user):
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def person(db):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"pw-{uid}@eaglelionsystems.com", username=f"pw_{uid}", is_password_autoset=False)
    user.set_password(OLD)
    user.save()
    return user


@pytest.mark.contract
class TestChangePassword:
    @pytest.mark.django_db
    def test_refusals(self, person):
        client = signed_in(person)
        url = "/auth/change-password/"
        assert client.post(url, {"new_password": NEW}).status_code == 400  # old one missing
        assert client.post(url, {"old_password": OLD}).status_code == 400  # new one missing
        assert client.post(url, {"old_password": "wrong", "new_password": NEW}).status_code == 400
        assert client.post(url, {"old_password": OLD, "new_password": "password"}).status_code == 400
        person.refresh_from_db()
        assert person.check_password(OLD)

    @pytest.mark.django_db
    def test_change_keeps_me_in_and_signs_out_other_devices(self, person):
        here, laptop = signed_in(person), signed_in(person)
        assert laptop.get("/api/users/me/").status_code == 200
        changed = here.post("/auth/change-password/", {"old_password": OLD, "new_password": NEW})
        assert changed.status_code == 200
        person.refresh_from_db()
        assert person.check_password(NEW)
        assert here.get("/api/users/me/").status_code == 200
        assert laptop.get("/api/users/me/").status_code in (401, 403)


@pytest.mark.contract
class TestSetFirstPassword:
    @pytest.mark.django_db
    def test_only_when_none_is_set_yet(self, person):
        client = signed_in(person)
        assert client.post("/auth/set-password/", {"password": NEW}).status_code == 400
        person.refresh_from_db()
        assert person.check_password(OLD)

    @pytest.mark.django_db
    def test_first_password(self, person):
        User.objects.filter(pk=person.pk).update(is_password_autoset=True)
        client = signed_in(User.objects.get(pk=person.pk))
        assert client.post("/auth/set-password/", {}).status_code == 400
        assert client.post("/auth/set-password/", {"password": "password"}).status_code == 400
        done = client.post("/auth/set-password/", {"password": NEW})
        assert done.status_code == 200
        person.refresh_from_db()
        assert person.check_password(NEW) and not person.is_password_autoset
