# Python imports
import logging

# Django imports
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string

# Third party imports
from celery import shared_task

# Module imports
from plane.db.models import User, Workspace
from plane.license.utils.instance_value import get_email_configuration
from plane.utils.email import generate_plain_text_from_html
from plane.utils.exception_logger import log_exception


@shared_task
def direct_user_welcome_email(current_site, user_id, workspace_id, invitor_id):
    """
    Tell a directly created user where to sign in. The temporary password is
    never emailed; the admin shares it out of band.
    """
    try:
        user = User.objects.get(id=user_id)
        workspace = Workspace.objects.get(id=workspace_id)
        invitor = User.objects.filter(id=invitor_id).first()
        invitor_name = (invitor.full_name or invitor.display_name) if invitor else "An administrator"

        subject = f"{invitor_name} created your account for {workspace.name} on Eaglelion"
        context = {
            "first_name": user.first_name or user.display_name,
            "email": user.email,
            "workspace_name": workspace.name,
            "invitor_name": invitor_name,
            "login_url": current_site,
        }

        html_content = render_to_string("emails/user/direct_user_welcome.html", context)
        text_content = generate_plain_text_from_html(html_content)

        (
            EMAIL_HOST,
            EMAIL_HOST_USER,
            EMAIL_HOST_PASSWORD,
            EMAIL_PORT,
            EMAIL_USE_TLS,
            EMAIL_USE_SSL,
            EMAIL_FROM,
        ) = get_email_configuration()

        connection = get_connection(
            host=EMAIL_HOST,
            port=int(EMAIL_PORT),
            username=EMAIL_HOST_USER,
            password=EMAIL_HOST_PASSWORD,
            use_tls=EMAIL_USE_TLS == "1",
            use_ssl=EMAIL_USE_SSL == "1",
        )

        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=EMAIL_FROM,
            to=[user.email],
            connection=connection,
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send()
        logging.getLogger("plane.worker").info("Direct user welcome email sent.")
    except Exception as e:
        log_exception(e)
