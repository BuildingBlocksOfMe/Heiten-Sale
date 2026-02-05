from __future__ import annotations

import smtplib
from email.message import EmailMessage

from app.settings import settings


def send_magic_link(to_email: str, subject: str, body: str) -> None:
    """
    MVP: if SMTP settings are missing, print to console (so dev can click).
    """
    if not settings.smtp_host or not settings.smtp_from:
        print("==== MAGIC LINK EMAIL (dev mode) ====")
        print("TO:", to_email)
        print("SUBJECT:", subject)
        print(body)
        print("====================================")
        return

    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.ehlo()
        try:
            smtp.starttls()
        except smtplib.SMTPException:
            # allow non-TLS servers in dev
            pass
        if settings.smtp_user and settings.smtp_password:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)

