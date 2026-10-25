"""
Email backends that embed Eaglelion's logo in every email that asks for it. Templates show the logo with
`src="cid:eaglelion-logo"` (or `cid:eaglelion-logo-dark` on dark headers); the backend attaches the image inline,
so it shows in every mail client without the logo being hosted anywhere.
"""

# Python imports
from email.mime.image import MIMEImage
from pathlib import Path

# Django imports
from django.core.mail.backends.console import EmailBackend as ConsoleEmailBackend
from django.core.mail.backends.locmem import EmailBackend as LocmemEmailBackend
from django.core.mail.backends.smtp import EmailBackend as SMTPEmailBackend

ASSETS = Path(__file__).resolve().parent / "assets"
INLINE_IMAGES = {
    "eaglelion-logo": ASSETS / "eaglelion-mark.png",
    "eaglelion-logo-dark": ASSETS / "eaglelion-mark-dark.png",
}


def embed_logos(message):
    """Attach each referenced logo as an inline image (multipart/related)."""
    bodies = [message.body or ""] + [content for content, _ in getattr(message, "alternatives", []) or []]
    html = "".join(str(body) for body in bodies)
    wanted = [cid for cid in INLINE_IMAGES if f"cid:{cid}" in html]
    if not wanted:
        return message
    already = {part.get("Content-ID") for part in message.attachments if hasattr(part, "get")}
    for cid in wanted:
        if f"<{cid}>" in already:
            continue
        image = MIMEImage(INLINE_IMAGES[cid].read_bytes(), _subtype="png")
        image.add_header("Content-ID", f"<{cid}>")
        image.add_header("Content-Disposition", "inline", filename=f"{cid}.png")
        message.attach(image)
    message.mixed_subtype = "related"
    return message


class BrandedEmailMixin:
    def send_messages(self, email_messages):
        return super().send_messages([embed_logos(message) for message in email_messages or []])


class BrandedSMTPEmailBackend(BrandedEmailMixin, SMTPEmailBackend):
    pass


class BrandedConsoleEmailBackend(BrandedEmailMixin, ConsoleEmailBackend):
    pass


class BrandedLocmemEmailBackend(BrandedEmailMixin, LocmemEmailBackend):
    pass
