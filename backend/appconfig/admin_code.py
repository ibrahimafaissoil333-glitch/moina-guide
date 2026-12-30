"""Code administrateur : haché dans ``app_config`` (clé ``admin_code_hash``), sinon variable ADMIN_CODE."""

import hmac
import os

from core import ratelimit
from core.http import now_utc
from core.security import check_password, hash_password

from .models import AppConfig

BUCKET = "adm"
GLOBAL_KEY = "adm:*"  # toutes adresses confondues : contre les attaques venant de nombreuses adresses
GLOBAL_LIMIT = 40


def _matches(code: str) -> bool:
    stored = AppConfig.get("admin_code_hash")
    if stored:
        return check_password(code, stored)
    env = os.environ.get("ADMIN_CODE", "")
    return bool(env) and hmac.compare_digest(code.encode(), env.encode())


def admin_code_ok(request) -> bool:
    """Vérifie l'en-tête X-Admin-Code. Après 8 erreurs, l'adresse est bloquée 30 minutes."""
    code = request.headers.get("X-Admin-Code", "")
    if not code or ratelimit.is_blocked(request, BUCKET):
        return False
    if ratelimit.is_blocked(request, BUCKET, limit=GLOBAL_LIMIT, key=GLOBAL_KEY):
        return False
    ok = _matches(code)
    if not ok:
        ratelimit.too_many(request, BUCKET, 8, 30)
        ratelimit.count(GLOBAL_KEY, GLOBAL_LIMIT, 30)
    return ok


def set_admin_code(code: str) -> None:
    AppConfig.objects.update_or_create(key="admin_code_hash", defaults={"value": hash_password(code), "updated_at": now_utc()})
