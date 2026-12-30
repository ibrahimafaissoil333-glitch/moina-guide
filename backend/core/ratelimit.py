"""Limitation des essais (connexion, code admin…), stockée dans la table ``rate_limit``."""

import logging
from datetime import timedelta

from django.db import connection

from .http import now_utc
from .models import RateLimit

log = logging.getLogger("moina")


def client_ip(request) -> str:
    """Adresse IP réelle : sur Vercel, ces en-têtes sont réécrits par Vercel et ne peuvent pas être falsifiés."""
    forwarded = (
        (request.headers.get("X-Vercel-Forwarded-For") or request.headers.get("X-Forwarded-For", "")).split(",")[0].strip()
    )
    return forwarded or request.headers.get("X-Real-Ip", "") or "inconnu"


def _key(request, bucket: str) -> str:
    return f"{bucket}:{client_ip(request)}"


SQL_COUNT = """
    INSERT INTO rate_limit (k, n, since) VALUES (%s, 1, now())
    ON CONFLICT (k) DO UPDATE SET
      n = CASE WHEN rate_limit.since < now() - make_interval(mins => %s) THEN 1 ELSE rate_limit.n + 1 END,
      since = CASE WHEN rate_limit.since < now() - make_interval(mins => %s) THEN now() ELSE rate_limit.since END
    RETURNING n
"""


def count(key: str, limit: int, minutes: int) -> bool:
    """Ajoute un essai sur ``key`` ; True si la limite est dépassée pendant la fenêtre de ``minutes``."""
    try:
        with connection.cursor() as cur:
            cur.execute(SQL_COUNT, [key, minutes, minutes])
            return cur.fetchone()[0] > limit
    except Exception:  # si le compteur échoue, on ne bloque pas les gens
        log.exception("rate limit")
        return False


def too_many(request, bucket: str, limit: int, minutes: int) -> bool:
    """Compte un essai ; renvoie True si la limite est dépassée pendant la fenêtre de ``minutes``.

    Une seule requête SQL atomique, pour rester juste même avec des appels simultanés.
    """
    return count(_key(request, bucket), limit, minutes)


def is_blocked(request, bucket: str, limit: int = 8, minutes: int = 30, key: str | None = None) -> bool:
    row = RateLimit.objects.filter(k=key or _key(request, bucket)).first()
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


def cleanup() -> None:
    """Efface les compteurs de plus d'un jour (appelé par la tâche des rappels)."""
    RateLimit.objects.filter(since__lt=now_utc() - timedelta(days=1)).exclude(k="cron").delete()
