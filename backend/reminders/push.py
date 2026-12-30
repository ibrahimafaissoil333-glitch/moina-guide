"""Envoi des notifications Web Push (même paire de clés VAPID que la première version)."""

import json
import logging
import os
from functools import lru_cache

from core.http import now_utc

from .models import PushSubscription

log = logging.getLogger("moina")


@lru_cache(maxsize=1)
def _vapid():
    private = os.environ.get("VAPID_PRIVATE_KEY")
    if not (private and os.environ.get("VAPID_PUBLIC_KEY")):
        return None
    from py_vapid import Vapid

    return Vapid.from_string(private)


def send_push(user_id: str, payload: dict) -> int:
    """Envoie la notification à tous les appareils du compte ; renvoie le nombre d'envois réussis."""
    vapid = _vapid()
    if vapid is None:
        return 0
    from pywebpush import WebPushException, webpush

    claims = {"sub": os.environ.get("VAPID_SUBJECT", "mailto:contact@moina-guide.fr")}
    sent = 0
    for sub in PushSubscription.objects.filter(user_id=user_id):
        try:
            webpush(
                {"endpoint": sub.endpoint, "keys": sub.keys},
                json.dumps(payload, ensure_ascii=False),
                vapid_private_key=vapid,
                vapid_claims=dict(claims),
                ttl=600,
                headers={"Urgency": "high"},
                timeout=10,
            )
            sent += 1
            PushSubscription.objects.filter(endpoint=sub.endpoint).update(last_ok=now_utc())
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            if code in (404, 410):  # appareil désinstallé ou abonnement expiré
                sub.delete()
            else:
                log.warning("push %s: %s", code, e)
    return sent
