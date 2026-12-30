"""``/api/config`` (réglages publics) et ``/api/admin`` (espace administrateur)."""

import calendar
import json
import os
from datetime import UTC, datetime

from django.utils.dateparse import parse_date, parse_datetime

from accounts.models import User
from core import ratelimit
from core.http import action_of, api, body_json, iso, now_utc, reply
from payments.models import Payment

from .admin_code import admin_code_ok, set_admin_code
from .models import AppConfig

PRIVATE_KEYS = ("code", "recovery", "adminEmail", "log", "payments")
BAD_CODE = {"error": "Code administrateur incorrect."}


def strip_private(value) -> dict:
    out = dict(value or {})
    for k in PRIVATE_KEYS:
        out.pop(k, None)
    return out


@api
def config(request):
    if request.method == "GET":
        row = AppConfig.objects.filter(key="app").first()
        return reply(200, {"config": strip_private(row.value) if row else None, "updated": iso(row.updated_at) if row else None})
    if request.method == "PUT":
        if not admin_code_ok(request):
            return reply(403, BAD_CODE)
        cfg = strip_private(body_json(request).get("config"))
        if len(json.dumps(cfg, ensure_ascii=False)) > 8_000_000:
            return reply(413, {"error": "Contenu trop lourd (vidéo ou photos)."})
        AppConfig.objects.update_or_create(key="app", defaults={"value": cfg, "updated_at": now_utc()})
        return reply(200, {"ok": True})
    return reply(405, {"error": "Méthode non prise en charge."})


def add_months(dt: datetime, months: int) -> datetime:
    y, m = divmod(dt.month - 1 + months, 12)
    year, month = dt.year + y, m + 1
    return dt.replace(year=year, month=month, day=min(dt.day, calendar.monthrange(year, month)[1]))


def next_until(current, plan):
    """Nouvelle date de fin d'abonnement après un paiement validé (prolonge si encore actif)."""
    if plan == "unique":
        return None
    now = now_utc()
    base = current if current and current > now else now
    return add_months(base, 12 if plan == "an" else 1)


def parse_until(value):
    if not value:
        return None
    dt = parse_datetime(str(value))
    if dt is None:
        d = parse_date(str(value)[:10])
        dt = datetime(d.year, d.month, d.day, tzinfo=UTC) if d else None
    if dt is not None and dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


@api
def admin(request):
    action = action_of(request)
    if action == "reset" and request.method == "POST":
        if ratelimit.too_many(request, "adm-reset", 5, 60):
            return reply(429, {"error": "Trop d'essais. Réessayez dans une heure."})
        b = body_json(request)
        given = "".join(str(b.get("recovery") or "").split()).upper()
        expected = "".join(os.environ.get("RECOVERY_CODE", "").split()).upper()
        if not expected or given != expected:
            return reply(403, {"error": "Code de secours incorrect."})
        code = str(b.get("code") or "")
        if len(code) < 8:
            return reply(400, {"error": "8 caractères minimum."})
        set_admin_code(code)
        return reply(200, {"ok": True})

    if not admin_code_ok(request):
        return reply(403, BAD_CODE)

    if action == "check":
        return reply(200, {"ok": True})
    if action == "code" and request.method == "POST":
        code = str(body_json(request).get("code") or "")
        if len(code) < 8:
            return reply(400, {"error": "8 caractères minimum."})
        set_admin_code(code)
        return reply(200, {"ok": True})
    if action == "users" and request.method == "GET":
        return reply(200, {"users": [u.public() for u in User.objects.order_by("-last_seen")[:2000]]})
    if action == "user" and request.method == "PATCH":
        return patch_user(body_json(request))
    if action == "user" and request.method == "DELETE":
        User.objects.filter(id=str(request.GET.get("id", ""))).delete()
        return reply(200, {"ok": True})
    if action == "payments" and request.method == "GET":
        return reply(200, {"payments": [p.public(admin=True) for p in Payment.objects.order_by("-created_at")[:500]]})
    if action == "payment" and request.method == "PATCH":
        return patch_payment(body_json(request))
    return reply(404, {"error": "Action inconnue."})


def patch_user(b):
    user = User.objects.filter(id=str(b.get("id") or "")).first()
    if not user:
        return reply(404, {"error": "Compte introuvable."})
    if "fn" in b:
        user.first_name = str(b["fn"] or "")[:60]
    if "ln" in b:
        user.last_name = str(b["ln"] or "")[:60]
    if "em" in b:
        user.email = str(b["em"] or "").strip().lower()[:200]
    if "premium" in b:
        user.premium = bool(b["premium"])
    if "until" in b:
        user.premium_until = parse_until(b["until"])
    if "blocked" in b:
        user.blocked = bool(b["blocked"])
    user.save()
    return reply(200, {"user": user.public()})


def patch_payment(b):
    status = "ok" if b.get("status") == "ok" else "refused"
    pay = Payment.objects.filter(id=str(b.get("id") or "")).first()
    if not pay:
        return reply(404, {"error": "Paiement introuvable."})
    pay.status = status
    pay.save(update_fields=["status"])
    user_out = None
    if status == "ok" and pay.user_id:
        plan = (AppConfig.get("app", {}) or {}).get("pay", {}) or {}
        user = User.objects.filter(id=pay.user_id).first()
        if user:
            user.premium = True
            user.premium_until = next_until(user.premium_until, plan.get("plan", "mois"))
            user.save(update_fields=["premium", "premium_until"])
            user_out = user.public()
    return reply(200, {"ok": True, "user": user_out})
