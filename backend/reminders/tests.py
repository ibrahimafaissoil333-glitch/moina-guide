from datetime import datetime, timedelta

import pytest

from core.models import RateLimit
from core.security import ack_signature
from reminders import schedule
from reminders.models import PushSubscription, ReminderSent
from reminders.schedule import alert_minute, due_items, paris_now
from userdata.models import UserState

# --- logique des horaires (sans base de données) ---


def test_alert_minute():
    assert alert_minute({"time": "08:30"}, "2026-12-30") == 510
    assert alert_minute({"time": "08:30", "before": 15}, "2026-12-30") == 495
    assert alert_minute({"time": "08:30", "date": "2026-12-31"}, "2026-12-30") is None
    # 5 h avant un rappel de 02:00 le 31 → alerte la veille à 21:00
    assert alert_minute({"time": "02:00", "before": 300, "date": "2026-12-31"}, "2026-12-30") == 1260
    assert alert_minute({"time": "02:00", "before": 300}, "2026-12-30") == 1260


def test_due_items_advance_rings_twice_and_meds():
    rems = [
        {"id": "r1", "on": True, "time": "10:00", "before": 30, "mail": "x@y.fr", "label": "Écho"},
        {"id": "off", "on": False, "time": "10:00"},
        {"id": "bad", "on": True, "time": "10h"},
    ]
    meds = {
        "meds": [{"id": "m1", "on": True, "name": "Fer", "dose": "1 cp", "times": ["08:00", "20:00"]}],
        "medLog": {"2026-12-30": {"m1|08:00": True}},
    }
    items = due_items(rems, meds, "2026-12-30")
    assert [(i.id, i.minute) for i in items] == [("r1", 570), ("r1-h", 600), ("med-m1-20:00", 1200)]
    assert items[1].rem["mail"] == ""  # l'e-mail ne part qu'une fois, à l'avance
    assert items[2].label == "Médicament : Fer — 1 cp"


def test_notification_text():
    item = schedule.Due("r1", 570, "Écho", {"time": "10:00", "before": 300, "who": "Paul"}, "rem")
    n = schedule.notification(item, {"u": "u"})
    assert n["body"] == "À 10:00 (dans 5 h) · Paul est prévenu(e) — touchez pour arrêter"
    assert n["title"] == "⏰ Écho" and n["tag"] == "rem-r1"


# --- abonnements et arrêt ---


def test_push_subscriptions(logged, user):
    sub = {"endpoint": "https://push.example/abc", "keys": {"p256dh": "k", "auth": "a"}}
    assert logged.post("/api/push", {"sub": {"endpoint": "http://pas-https"}}).status_code == 400
    assert logged.post("/api/push", {"sub": sub, "device": "iPhone"}).status_code == 200
    assert logged.get("/api/push").json_body == {"devices": 1}
    assert logged.delete("/api/push", {"sub": sub}).status_code == 200
    assert PushSubscription.objects.count() == 0


def test_ack_from_notification(api, user):
    ReminderSent.objects.create(user=user, rem_id="r1", day="2026-12-30")
    bad = {"u": user.id, "r": "r1", "d": "2026-12-30", "s": "0" * 32}
    assert api.post("/api/push?action=ack", bad).status_code == 400
    good = dict(bad, s=ack_signature(user.id, "r1", "2026-12-30"))
    assert api.post("/api/push?action=ack", good).status_code == 200
    assert ReminderSent.objects.get(user=user, rem_id="r1").acked


# --- tâche des rappels (/api/cron) ---


@pytest.fixture
def reminder_now(user):
    """Un rappel programmé à la minute actuelle (heure de Paris), avec une personne à prévenir."""
    now = datetime.now(schedule.PARIS)
    UserState.objects.create(
        user=user,
        data={
            "proto": {
                "settings": {"gap": "1 min"},
                "reminders": [
                    {
                        "id": "r1",
                        "on": True,
                        "time": now.strftime("%H:%M"),
                        "label": "Biberon",
                        "mail": "papa@example.fr",
                        "who": "Paul",
                    }
                ],
            }
        },
    )
    return now


def open_gate():
    RateLimit.objects.filter(k="cron").update(since=datetime.now(schedule.PARIS) - timedelta(minutes=1))


def test_cron_sends_once_then_repeats_until_stopped(api, user, reminder_now, no_network):
    r = api.get("/api/cron").json_body
    assert r["actions"] == 1 and r["details"][0]["mail"] == "sent"
    assert len(no_network["pushes"]) == 1 and len(no_network["mails"]) == 1
    assert no_network["mails"][0][0] == "papa@example.fr"

    assert api.get("/api/cron").json_body.get("skipped") is True  # au plus un passage toutes les 20 s

    open_gate()
    ReminderSent.objects.filter(rem_id="r1").update(last_at=datetime.now(schedule.PARIS) - timedelta(minutes=2))
    r = api.get("/api/cron").json_body
    assert r["details"] == [{"id": "r1", "repeat": 2, "push": 1}]
    assert no_network["pushes"][-1][1]["tag"] == "rem-r1-2"  # chaque répétition sonne à nouveau sur iPhone
    assert len(no_network["mails"]) == 1  # l'e-mail n'est jamais renvoyé

    ReminderSent.objects.filter(rem_id="r1").update(acked=True, last_at=datetime.now(schedule.PARIS) - timedelta(minutes=2))
    open_gate()
    assert api.get("/api/cron").json_body["actions"] == 0  # arrêté : plus de sonnerie


def test_cron_ignores_blocked_accounts(api, user, reminder_now, no_network):
    type(user).objects.filter(id=user.id).update(blocked=True)
    assert api.get("/api/cron").json_body["actions"] == 0


def test_paris_now_format():
    p = paris_now(datetime(2026, 7, 1, 10, 5, tzinfo=schedule.PARIS))
    assert (p.day, p.minute) == ("2026-07-01", 605)
