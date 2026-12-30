"""Limitation des essais (connexion, code admin…), stockée dans la table ``rate_limit``."""

import logging
from datetime import timedelta

from django.db import connection

from .http import now_utc
from .models import RateLimit

log = logging.getLogger("moina")


def client_ip(request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded or request.headers.get("X-Real-Ip", "") or "inconnu"


def _key(request, bucket: str) -> str:
    return f"{bucket}:{client_ip(request)}"


def too_many(request, bucket: str, limit: int, minutes: int) -> bool:
    """Compte un essai ; renvoie True si la limite est dépassée pendant la fenêtre de ``minutes``.

    Une seule requête SQL atomique, pour rester juste même avec des appels simultanés.
    """
    try:
        with connection.cursor() as cur:
            cur.execute(
                """
                INSERT INTO rate_limit (k, n, since) VALUES (%s, 1, now())
                ON CONFLICT (k) DO UPDATE SET
                  n = CASE WHEN rate_limit.since < now() - make_interval(mins => %s) THEN 1 ELSE rate_limit.n + 1 END,
                  since = CASE WHEN rate_limit.since < now() - make_interval(mins => %s) THEN now() ELSE rate_limit.since END
                RETURNING n
                """,
                [_key(request, bucket), minutes, minutes],
            )
            return cur.fetchone()[0] > limit
    except Exception:  # si le compteur échoue, on ne bloque pas les gens
        log.exception("rate limit")
        return False


def is_blocked(request, bucket: str, limit: int = 8, minutes: int = 30) -> bool:
    row = RateLimit.objects.filter(k=_key(request, bucket)).first()
    return bool(row and row.n >= limit and row.since > now_utc() - timedelta(minutes=minutes))


def clear(request, bucket: str) -> None:
    RateLimit.objects.filter(k=_key(request, bucket)).delete()


def cron_gate(seconds: int = 20) -> bool:
    """True si la tâche des rappels peut tourner (au plus une fois toutes les ``seconds`` secondes)."""
    with connection.cursor() as cur:
        cur.execute(
            """
            INSERT INTO rate_limit (k, n, since) VALUES ('cron', 1, now())
            ON CONFLICT (k) DO UPDATE SET since = now(), n = rate_limit.n + 1
            WHERE rate_limit.since < now() - make_interval(secs => %s)
            RETURNING k
            """,
            [seconds],
        )
        return cur.fetchone() is not None
