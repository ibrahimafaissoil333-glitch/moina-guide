"""Envoi d'e-mails : Brevo en priorité, Resend sinon."""

import json
import logging
import os
import urllib.error
import urllib.request

log = logging.getLogger("moina")


def _post(url: str, headers: dict, payload: dict) -> str:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return "sent" if 200 <= res.status < 300 else f"error {res.status}"
    except urllib.error.HTTPError as e:
        return f"error {e.code}"
    except OSError as e:
        log.warning("mail: %s", e)
        return "error network"


def send_mail(to: str, subject: str, html: str, text: str) -> str:
    brevo = os.environ.get("BREVO_API_KEY")
    if brevo:
        sender = os.environ.get("MAIL_FROM_EMAIL", "rappels@moina-guide.fr")
        return _post(
            "https://api.brevo.com/v3/smtp/email",
            {"api-key": brevo, "Content-Type": "application/json", "Accept": "application/json"},
            {
                "sender": {"name": "Moina", "email": sender},
                "to": [{"email": to}],
                "subject": subject,
                "htmlContent": html,
                "textContent": text,
            },
        )
    resend = os.environ.get("RESEND_API_KEY")
    if not resend:
        return "no-key"
    return _post(
        "https://api.resend.com/emails",
        {"Authorization": f"Bearer {resend}", "Content-Type": "application/json"},
        {
            "from": os.environ.get("MAIL_FROM", "Moina <rappels@moina-guide.fr>"),
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text,
        },
    )
