# Python imports
import logging

# Third party imports
from celery import shared_task

# Module imports
from plane.bgtasks.forgot_password_task import _send
from plane.utils.exception_logger import log_exception

TEMPLATE = "emails/auth/signup_verification.html"

MESSAGES = {
    "code": {
        "subject": "Your Eaglelion sign-up code is {code}",
        "heading": "Confirm your email address",
        "preheader": "Your Eaglelion sign-up code {code} is valid for {minutes} minutes.",
        "message": (
            "Enter this code on the sign-up page to confirm this address and create your account. It is valid for "
            "the next {minutes} minutes. Never share it with anyone."
        ),
    },
    "existing": {
        "subject": "You already have an Eaglelion account",
        "heading": "You already have an account",
        "preheader": "Someone tried to create an Eaglelion account with this address.",
        "message": (
            "Someone tried to create a new Eaglelion account with this address, but it already has one. Sign in "
            'instead, or use "Forgot password" on the sign-in page if you don\'t remember your password.'
        ),
    },
    "email_change_taken": {
        "subject": "Someone tried to use your email address on Eaglelion",
        "heading": "Your address is already in use",
        "preheader": "Someone tried to move another Eaglelion account to this address.",
        "message": (
            "Someone signed in to another Eaglelion account tried to change its email to this address. This address "
            "already has an account, so nothing was changed. If you didn't expect this, tell your administrator."
        ),
    },
    "not_allowed": {
        "subject": "Eaglelion accounts are created by invitation",
        "heading": "Sign-up is by invitation",
        "preheader": "Someone tried to create an Eaglelion account with this address.",
        "message": (
            "Someone tried to create an Eaglelion account with this address, but accounts on this instance are only "
            "created by invitation. Ask a workspace administrator to invite you."
        ),
    },
}


@shared_task
def signup_verification_email(email, kind, code=None, minutes=None):
    """The email sent when someone asks to sign up with an address (see plane.authentication.signup_verification)."""
    try:
        texts = {key: value.format(code=code, minutes=minutes) for key, value in MESSAGES[kind].items()}
        subject = texts.pop("subject")
        _send(email, subject, TEMPLATE, {**texts, "code": code, "email": email})
        logging.getLogger("plane.worker").info("Sign-up verification email sent")
    except Exception as e:
        log_exception(e)
