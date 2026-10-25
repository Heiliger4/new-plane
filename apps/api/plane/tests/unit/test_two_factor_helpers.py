"""Two-factor helpers: switched off for the instance, which workspace a path opens, and setups that can't be read."""

from unittest import mock

import pytest
from django.test import override_settings

from plane.authentication import two_factor
from plane.db.models import UserTwoFactor, WorkspaceMember


@pytest.mark.unit
class TestTwoFactorHelpers:
    @pytest.mark.django_db
    def test_switched_off_for_the_instance_nobody_needs_codes(self, workspace, create_user):
        WorkspaceMember.objects.filter(workspace=workspace, member=create_user).update(require_two_factor=True)
        with override_settings(TWO_FACTOR_REQUIRED=False):
            assert not two_factor.is_required_for(create_user)
            assert not two_factor.is_required_in(create_user, workspace_slug=workspace.slug)
        with override_settings(TWO_FACTOR_REQUIRED=True, TWO_FACTOR_REQUIRED_FOR_EVERYONE=False):
            assert two_factor.is_required_in(create_user, workspace_id=workspace.id)
        with override_settings(TWO_FACTOR_REQUIRED=True, TWO_FACTOR_REQUIRED_FOR_EVERYONE=True):
            assert two_factor.is_required_in(create_user, workspace_slug="anything")

    @pytest.mark.django_db
    def test_workspace_of_a_path(self, workspace):
        assert two_factor.workspace_slug_of_path(f"/{workspace.slug}/projects/") == workspace.slug
        assert two_factor.workspace_slug_of_path(f"{workspace.slug}?x=1") == workspace.slug
        assert two_factor.workspace_slug_of_path("/") is None
        assert two_factor.workspace_slug_of_path(None) is None
        assert two_factor.workspace_slug_of_path("/invitations/") is None

    @pytest.mark.django_db
    def test_a_setup_that_cant_be_read_accepts_no_code(self, create_user):
        secret, _ = two_factor.start_setup(create_user)
        setup = UserTwoFactor.objects.get(user=create_user)
        setup.secret = "not-encrypted-with-our-key"
        setup.save()
        with mock.patch("plane.authentication.two_factor.totp.matching_step", return_value=None) as match:
            assert two_factor.check_code(setup, "123456") is None
        assert match.call_args.args[0] is None  # no secret was used
