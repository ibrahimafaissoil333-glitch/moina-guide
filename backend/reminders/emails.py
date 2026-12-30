from django.utils.html import escape

from .schedule import before_label, num


def reminder_email(rem: dict, who: str, label: str) -> tuple[str, str, str]:
    """E-mail envoyé à la personne « à prévenir » d'un rappel."""
    before = num(rem.get("before"))
    subject = f"Rappel Moina : {label} à {rem['time']}" + (f" (dans {before_label(before)})" if before else "")
    hello = f"Bonjour {rem['who']}," if rem.get("who") else "Bonjour,"
    text = (
        f"{hello}\n\nC'est l'heure : {label} ({rem['time']}).\n"
        f"{who} a programmé ce rappel sur Moina et vous a choisi(e) pour être prévenu(e). "
        "Pensez à l'appeler si besoin.\n\n— Moina · moina-guide.fr"
    )
    html = (
        '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;background:#F7F4FF;'
        'border-radius:20px;color:#24163A">'
        '<p style="margin:0 0 6px;font-size:13px;color:#4B2FB0;font-weight:bold">MOINA · RAPPEL</p>'
        f'<h1 style="margin:0 0 12px;font-size:24px">{escape(label)} à {escape(rem["time"])}</h1>'
        f"<p style=\"font-size:15px;line-height:1.5\">{escape(hello)}<br>C'est l'heure de ce rappel. "
        f"<b>{escape(who)}</b> l'a programmé sur Moina et vous a choisi(e) pour être prévenu(e).</p>"
        '<p style="font-size:15px;line-height:1.5">Pensez à l\'appeler si besoin.</p>'
        '<p style="font-size:12px;color:#8A7F9C;margin-top:20px">Moina · moina-guide.fr</p></div>'
    )
    return subject, html, text
