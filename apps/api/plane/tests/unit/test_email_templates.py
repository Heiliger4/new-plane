"""Emails load nothing from outside servers: no tracking pixels, CDN images, fonts or third-party links."""

# Python imports
import re
from pathlib import Path

# Third party imports
import pytest
from django.conf import settings
from django.template.loader import render_to_string

# BASE_DIR is the plane package; the templates folder sits next to it
EMAIL_DIR = Path(settings.BASE_DIR).parent / "templates" / "emails"
# HTML namespace declarations in the doctype are not requests
ALLOWED = ("http://www.w3.org/",)
OUTSIDE = re.compile(
    r"""(?:src|href|background)\s*=\s*["']?\s*(https?://[^"'\s>]+)|url\(\s*["']?(https?://[^"')\s]+)"""
)


# Any address written in a template, including inside {% if %} blocks a test render skips
ANY_URL = re.compile(r"https?://[^\s\"'<>{}()]+")


def email_templates():
    return sorted(path.relative_to(EMAIL_DIR.parent).as_posix() for path in EMAIL_DIR.rglob("*.html"))


@pytest.mark.unit
@pytest.mark.parametrize("name", email_templates())
def test_emails_load_nothing_from_outside(name):
    rendered = render_to_string(name, {})
    found = [url for match in OUTSIDE.findall(rendered) for url in match if url and not url.startswith(ALLOWED)]
    assert found == [], f"{name} loads or links {found}"

    source = (EMAIL_DIR.parent / name).read_text()
    written = [url for url in ANY_URL.findall(source) if not url.startswith(ALLOWED)]
    assert written == [], f"{name} contains {written}"


def branded_emails():
    # the shared layout and snippets start with "_"; every real email is built on the layout
    return [name for name in email_templates() if not Path(name).name.startswith("_")]


@pytest.mark.unit
@pytest.mark.parametrize("name", branded_emails())
def test_every_email_uses_the_eaglelion_layout(name):
    rendered = render_to_string(name, {})
    assert "cid:eaglelion-logo" in rendered, f"{name} has no Eaglelion logo"
    assert "Eaglelion System Group" in rendered, f"{name} has no Eaglelion footer"
