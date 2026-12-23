"""
Outgoing email over SMTP. Used only for password resets.
"""

import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import get_settings


def send_email(to: str, subject: str, text: str) -> None:
    """Send a plain-text email. Blocks: call it with ``asyncio.to_thread``."""
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)

    host, port, secure = str(settings.SMTP_HOST), settings.SMTP_PORT, ssl.create_default_context()
    server = (
        smtplib.SMTP_SSL(host, port, timeout=15, context=secure)
        if settings.SMTP_SECURITY == "ssl"
        else smtplib.SMTP(host, port, timeout=15)
    )
    with server:
        if settings.SMTP_SECURITY == "starttls":
            server.starttls(context=secure)
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD or "")
        server.send_message(message)
