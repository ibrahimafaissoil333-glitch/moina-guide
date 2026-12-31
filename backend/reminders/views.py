"""``/api/push`` (abonnements, arrêt d'un rappel) et ``/api/cron`` (envoi des rappels, chaque minute)."""

import hmac
import logging

from django.db import connection

from accounts.auth import current_user
from core import ratelimit
from core.http import api, body_json, now_utc, reply
from core.mail import send_mail
from core.security import ack_signature
from userdata.models import UserState

from .emails import reminder_email
from .models import PushSubscription, ReminderSent
from .push import send_push
from .schedule import WINDOW, due_items, notification, paris_now, ring_settings

log = logging.getLogger("moina")


@api
def push(request):
    if request.GET.get("action") == "ack" and request.method == "POST":
        return ack(request, body_json(request))
    me = current_user(request)
    if not me:
        return reply(401, {"error": "Connectez-vous."})
    b = body_json(request)
    sub = b.get("sub") if isinstance(b.get("sub"), dict) else {}
    if request.method == "POST":
        keys = sub.get("keys") if isinstance(sub.get("keys"), dict) else {}
        endpoint = str(sub.get("endpoint") or "")
        if not endpoint.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
            return reply(400, {"error": "Abonnement invalide."})
        PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={
                "user": me,
                "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
                "device": str(b.get("device") or "")[:40],
            },
        )
        return reply(200, {"ok": True})
    if request.method == "DELETE":
        endpoint = str(sub.get("endpoint") or b.get("endpoint") or "")
        PushSubscription.objects.filter(endpoint=endpoint, user_id=me.id).delete()
        return reply(200, {"ok": True})
    if request.method == "GET":
        return reply(200, {"devices": PushSubscription.objects.filter(user_id=me.id).count()})
    return reply(405, {"error": "Méthode non autorisée"})


def ack(request, b):
    """Arrête la répétition d'un rappel : depuis la notification (lien signé) ou depuis l'application."""
    uid, rid, day = "", str(b.get("r") or ""), str(b.get("d") or "")
    if b.get("s") and b.get("u") and hmac.compare_digest(ack_signature(str(b["u"]), rid, day), str(b["s"])):
        uid = str(b["u"])
    else:
        me = current_user(request)
        if me:
            uid = me.id
            day = day or paris_now().day
    if not uid or not rid:
        return reply(400, {"error": "Rappel inconnu."})
    ReminderSent.objects.filter(user_id=uid, rem_id=rid, day=day).update(acked=True)
    return reply(200, {"ok": True})


def _first_send(user_id: str, rem_id: str, day: str) -> bool:
    """Enregistre le premier envoi ; False si un autre passage l'a déjà fait (aucun doublon possible)."""
    with connection.cursor() as cur:
        cur.execute(
            "INSERT INTO reminder_sent (user_id, rem_id, day, count, last_at) VALUES (%s, %s, %s, 1, now()) "
            "ON CONFLICT DO NOTHING RETURNING rem_id",
            [user_id, rem_id, day],
        )
        return cur.fetchone() is not None


@api
def cron(request):
    if not ratelimit.cron_gate(20):
        return reply(200, {"ok": True, "skipped": True})
    now = paris_now()
    if now.minute % 60 == 0:  # une fois par heure : ménage des vieux compteurs d'essais
        ratelimit.cleanup()
    rows = UserState.objects.filter(user__blocked=False).values_list(
        "user_id", "user__first_name", "data__proto__reminders", "data__proto__settings", "data__meds"
    )
    out = []
    for user_id, first_name, rems, settings, meds in rows:
        gap, repeat = ring_settings(settings if isinstance(settings, dict) else {})
        for item in due_items(rems, meds, now.day):
            late = now.minute - item.minute
            if late < 0 or late > WINDOW + repeat * gap:
                continue
            ack_info = {"u": user_id, "r": item.id, "d": now.day, "s": ack_signature(user_id, item.id, now.day)}
            payload = notification(item, ack_info)
            sent = ReminderSent.objects.filter(user_id=user_id, rem_id=item.id, day=now.day).first()
            if sent is None:
                if late > WINDOW or not _first_send(user_id, item.id, now.day):
                    continue
                pushed = send_push(user_id, payload)
                mail = "no-mail"
                if item.kind == "rem" and item.rem.get("mail"):
                    subject, html, text = reminder_email(item.rem, first_name or "Une maman", item.label)
                    mail = send_mail(item.rem["mail"], subject, html, text)
                ReminderSent.objects.filter(user_id=user_id, rem_id=item.id, day=now.day).update(
                    status=f"push:{pushed} mail:{mail}"
                )
                out.append({"id": item.id, "push": pushed, "mail": mail})
            elif not sent.acked and sent.count < repeat and (now_utc() - sent.last_at).total_seconds() >= gap * 60 - 15:
                # pas encore arrêté : on renvoie la notification (jamais l'e-mail)
                ReminderSent.objects.filter(user_id=user_id, rem_id=item.id, day=now.day).update(
                    count=sent.count + 1, last_at=now_utc()
                )
                # nouvel identifiant à chaque répétition : sinon l'iPhone remplace la notification sans sonner
                payload["tag"] = f"{payload['tag']}-{sent.count + 1}"
                out.append({"id": item.id, "repeat": sent.count + 1, "push": send_push(user_id, payload)})
    return reply(200, {"ok": True, "at": {"day": now.day, "min": now.minute}, "actions": len(out), "details": out})
