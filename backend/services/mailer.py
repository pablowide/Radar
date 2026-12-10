"""Envío de emails transaccionales (verificación de cuenta, recuperación de contraseña) por SMTP.
Sin servicios pagos: sirve el SMTP de Google Workspace con una contraseña de aplicación, o cualquier
SMTP propio. Nunca se usa para prospección: la plataforma no envía comunicaciones comerciales."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from backend.config import get_settings

log = logging.getLogger("wide_radar.mail")


class MailNotConfigured(RuntimeError):
    pass


def send_mail(to: str, subject: str, text: str) -> None:
    s = get_settings()
    if not s.smtp_ready:
        raise MailNotConfigured("SMTP no configurado")
    msg = EmailMessage()
    msg["From"] = s.smtp_from or s.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text, cte="8bit")  # sin quoted-printable: los enlaces quedan enteros
    ctx = ssl.create_default_context()
    if s.smtp_port == 465:
        with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ctx, timeout=20) as smtp:
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            if s.smtp_starttls:
                smtp.starttls(context=ctx)
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    log.info("Email enviado: %s", subject)
