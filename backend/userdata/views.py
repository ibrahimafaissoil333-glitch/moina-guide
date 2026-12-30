"""``/api/state`` : sauvegarde des données de chaque compte."""

import json

from accounts.auth import current_user
from core.http import api, body_json, iso, now_utc, reply

from .models import UserState

MAX_BYTES = 5_000_000


@api
def state(request):
    me = current_user(request)
    if not me:
        return reply(401, {"error": "Session expirée. Reconnectez-vous."})
    if request.method == "GET":
        row = UserState.objects.filter(user_id=me.id).first()
        return reply(200, {"data": row.data, "updated": iso(row.updated_at)} if row else {"data": None})
    if request.method == "PUT":
        data = body_json(request).get("data")
        data = data if isinstance(data, dict) else {}
        if len(json.dumps(data, ensure_ascii=False)) > MAX_BYTES:
            return reply(413, {"error": "Trop de données (photos trop lourdes)."})
        UserState.objects.update_or_create(user_id=me.id, defaults={"data": data, "updated_at": now_utc()})
        return reply(200, {"ok": True})
    return reply(405, {"error": "Méthode non prise en charge."})
