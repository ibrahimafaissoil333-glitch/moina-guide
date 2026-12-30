"""Couche HTTP commune : réponses JSON, CORS, lecture du corps, erreurs."""

import functools
import json
import logging
import re
from datetime import UTC, datetime

from django.conf import settings
from django.http import HttpResponse, JsonResponse

log = logging.getLogger("moina")
SERVER_ERROR = "Erreur du serveur, réessayez."


def iso(dt):
    """Date au format de JavaScript (``2026-12-30T09:15:02.657Z``), comme la première version."""
    if dt is None:
        return None
    return dt.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def reply(status: int, body: dict) -> JsonResponse:
    res = JsonResponse(body, status=status, json_dumps_params={"ensure_ascii": False})
    res["Cache-Control"] = "no-store"
    return res


def body_json(request) -> dict:
    if request.method == "GET":
        return {}
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _add_cors(request, res):
    origin = request.headers.get("Origin", "")
    if origin in settings.ALLOWED_ORIGINS or re.match(settings.ALLOWED_ORIGIN_RE, origin):
        res["Access-Control-Allow-Origin"] = origin
        res["Vary"] = "Origin"
        res["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Admin-Code"
        res["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    return res


def api(view):
    """Décore une vue d'API : CORS, préflight OPTIONS, et une erreur 500 propre en cas de souci."""

    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.method == "OPTIONS":
            return _add_cors(request, HttpResponse(status=204))
        try:
            res = view(request, *args, **kwargs)
        except Exception:  # on ne montre jamais le détail d'une erreur au client
            log.exception("api error on %s", request.path)
            res = reply(500, {"error": SERVER_ERROR})
        return _add_cors(request, res)

    return wrapper


def action_of(request) -> str:
    return str(request.GET.get("action", ""))


def now_utc():
    return datetime.now(UTC)
