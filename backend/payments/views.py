"""``/api/payments`` : un client déclare un paiement, l'admin le valide ensuite."""

from accounts.auth import current_user
from appconfig.models import AppConfig
from core.http import api, body_json, reply
from core.security import random_id

from .models import Payment

METHODS = ("stripe", "paypal", "bank")


@api
def payments(request):
    me = current_user(request)
    if not me:
        return reply(401, {"error": "Session expirée. Reconnectez-vous."})
    if request.method == "GET":
        mine = Payment.objects.filter(user_id=me.id).order_by("-created_at")[:20]
        return reply(200, {"payments": [p.public() for p in mine]})
    if request.method == "POST":
        b = body_json(request)
        method = b.get("method")
        if method not in METHODS:
            return reply(400, {"error": "Moyen de paiement inconnu."})
        pending = Payment.objects.filter(user_id=me.id, status="pending").first()
        if pending:
            return reply(200, {"ok": True, "id": pending.id})
        pay_cfg = (AppConfig.get("app", {}) or {}).get("pay") or {}
        price = pay_cfg.get("price")
        pay = Payment.objects.create(
            id=random_id("pay", 6),
            user_id=me.id,
            name=f"{me.first_name} {me.last_name}".strip(),
            email=me.email,
            method=method,
            amount="" if price is None else str(price),
            reference=str(b.get("ref") or "")[:40],
        )
        return reply(200, {"ok": True, "id": pay.id})
    return reply(405, {"error": "Méthode non prise en charge."})
