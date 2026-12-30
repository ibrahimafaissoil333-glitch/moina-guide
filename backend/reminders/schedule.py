"""Calcul des rappels dus — logique pure, sans base de données, donc facile à tester.

Les heures sont en minutes depuis minuit, heure de Paris.
"""

import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
WINDOW = 5  # minutes de retard tolérées pour un premier envoi
GAPS = {"30 s": 1, "1 min": 1, "2 min": 2, "5 min": 5}  # intervalle de répétition (minutes)
MAX_RING_MINUTES = 180  # sonne jusqu'à l'arrêt, au plus 3 heures si personne ne répond
HHMM = re.compile(r"^\d{2}:\d{2}$")


@dataclass
class Due:
    id: str
    minute: float
    label: str
    rem: dict
    kind: str  # "rem" (rappel) ou "med" (médicament)


@dataclass
class ParisNow:
    day: str
    minute: int


def paris_now(at: datetime | None = None) -> ParisNow:
    t = (at or datetime.now(PARIS)).astimezone(PARIS)
    return ParisNow(day=t.strftime("%Y-%m-%d"), minute=t.hour * 60 + t.minute)


def num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def js_num(x: float) -> str:
    """Affiche un nombre comme JavaScript (5 et non 5.0)."""
    return str(int(x)) if float(x).is_integer() else str(x)


def before_label(before: float) -> str:
    return f"{js_num(before / 60)} h" if before >= 60 else f"{js_num(before)} min"


def hhmm(text: str) -> int:
    return int(text[:2]) * 60 + int(text[3:5])


def alert_minute(rem: dict, day: str):
    """Minute d'alerte d'un rappel aujourd'hui (« Me prévenir … avant » compris), ou None s'il n'est pas dû."""
    t = hhmm(rem["time"]) - num(rem.get("before"))
    if t >= 0:
        return t if (not rem.get("date") or rem.get("date") == day) else None
    if not rem.get("date"):  # rappel de tous les jours : l'alerte tombe la veille au soir
        return t + 1440
    prev = (date.fromisoformat(rem["date"]) - timedelta(days=1)).isoformat()
    return t + 1440 if prev == day else None


def ring_settings(settings: dict | None) -> tuple[int, int]:
    """(intervalle en minutes, nombre maximal d'envois) d'après les réglages de sonnerie."""
    gap = GAPS.get((settings or {}).get("gap"), 1)
    return gap, math.ceil(MAX_RING_MINUTES / gap)


def due_items(reminders, meds, day: str) -> list[Due]:
    items: list[Due] = []
    for r in reminders if isinstance(reminders, list) else []:
        if not isinstance(r, dict) or not r.get("on") or not HHMM.match(str(r.get("time") or "")):
            continue
        t = alert_minute(r, day)
        if t is None:
            continue
        label = r.get("label") or "Rappel"
        items.append(Due(str(r.get("id")), t, label, r, "rem"))
        if num(r.get("before")):
            # avec une avance, ça sonne aussi à l'heure exacte (sans renvoyer l'e-mail)
            exact = {**r, "before": 0, "mail": ""}
            t0 = alert_minute(exact, day)
            if t0 is not None:
                items.append(Due(f"{r.get('id')}-h", t0, label, exact, "rem"))

    md = meds if isinstance(meds, dict) else {}
    taken = (md.get("medLog") or {}).get(day) or {}
    for m in md.get("meds") if isinstance(md.get("meds"), list) else []:
        if not isinstance(m, dict) or not m.get("on"):
            continue
        for tm in m.get("times") or []:
            if not HHMM.match(str(tm)) or taken.get(f"{m.get('id')}|{tm}"):
                continue
            label = "Médicament : " + str(m.get("name") or "") + (" — " + str(m["dose"]) if m.get("dose") else "")
            items.append(Due(f"med-{m.get('id')}-{tm}", hhmm(tm), label, {"time": tm}, "med"))
    return items


def notification(item: Due, ack: dict) -> dict:
    before = num(item.rem.get("before"))
    when = f"À {item.rem['time']} (dans {before_label(before)})" if before else f"C'est l'heure : {item.rem['time']}"
    who = f" · {item.rem['who']} est prévenu(e)" if item.rem.get("who") else ""
    return {"title": "⏰ " + item.label, "body": when + who + " — touchez pour arrêter", "tag": "rem-" + item.id, "ack": ack}
