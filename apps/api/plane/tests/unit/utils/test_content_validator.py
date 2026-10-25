"""Saved content is checked: binary documents must look like documents, HTML is cleaned and size-limited."""

import base64
from unittest import mock

import pytest

from plane.utils import content_validator
from plane.utils.content_validator import has_alphanumeric, validate_binary_data, validate_html_content


@pytest.mark.unit
class TestBinaryContent:
    def test_documents_pass_and_disguised_pages_do_not(self):
        assert validate_binary_data(None) == (True, None)
        assert validate_binary_data(b"\x01\x02plain document state") == (True, None)
        assert validate_binary_data(base64.b64encode(b"\x01\x02state").decode()) == (True, None)
        assert validate_binary_data("not base64 at all!!")[0] is False
        assert validate_binary_data(b"<script>alert(1)</script>")[0] is False
        assert validate_binary_data(b"javascript:alert(1)")[0] is False
        with mock.patch.object(content_validator, "MAX_SIZE", 4):
            assert validate_binary_data(b"12345")[0] is False


@pytest.mark.unit
class TestHtmlContent:
    def test_cleaning(self):
        assert validate_html_content("") == (True, None, None)
        valid, error, clean = validate_html_content('<p onclick="x()">Hi<script>alert(1)</script></p><img src=x>')
        assert valid and error is None
        assert "<script" not in clean and "onclick" not in clean and "Hi" in clean
        with mock.patch.object(content_validator, "MAX_SIZE", 10):
            assert validate_html_content("<p>" + "x" * 20 + "</p>")[0] is False

    def test_a_cleaner_failure_refuses_the_content(self):
        with mock.patch.object(content_validator.nh3, "clean", side_effect=RuntimeError("boom")):
            assert validate_html_content("<p>x</p>") == (False, "Failed to sanitize HTML", None)

    def test_removals_are_reported_even_if_they_cannot_be_summarised(self):
        with mock.patch("json.dumps", side_effect=TypeError("no")):
            valid, _, clean = validate_html_content("<p>ok</p><iframe src=x></iframe>")
        assert valid and "<iframe" not in clean

    def test_a_broken_diff_never_blocks_saving(self):
        with mock.patch.object(content_validator, "BeautifulSoup", side_effect=ValueError("bad")):
            assert content_validator._compute_html_sanitization_diff("<p>a</p>", "<p>a</p>") == {
                "removed_tags": {},
                "removed_attributes": {},
            }

    def test_has_alphanumeric(self):
        assert has_alphanumeric("Plan 1") and not has_alphanumeric("!!! ---")
