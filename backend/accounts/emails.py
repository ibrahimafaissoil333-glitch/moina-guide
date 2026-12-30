from django.utils.html import escape


def reset_email(first_name: str, link: str) -> tuple[str, str, str]:
    name = escape(first_name or "")
    hello = f"Bonjour {name}," if name else "Bonjour,"
    html = (
        '<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;color:#24163A">'
        '<h2 style="margin:0 0 12px">Réinitialiser votre mot de passe</h2>'
        f"<p>{hello}</p>"
        "<p>Vous avez demandé à changer votre mot de passe Moina. "
        "Appuyez sur le bouton ci-dessous pour en choisir un nouveau.</p>"
        f'<p style="text-align:center;margin:28px 0"><a href="{escape(link)}" style="background:#6B4BD8;color:#fff;'
        'text-decoration:none;padding:14px 26px;border-radius:24px;font-weight:bold;display:inline-block">'
        "Choisir un nouveau mot de passe</a></p>"
        '<p style="font-size:13px;color:#6B6078">Ce lien est valable 1 heure et ne sert qu\'une fois. '
        "Si vous n'avez rien demandé, ignorez simplement cet e-mail : votre mot de passe ne change pas.</p>"
        '<p style="font-size:13px;color:#6B6078">— L\'équipe Moina · moina-guide.fr</p></div>'
    )
    text = (
        f"{'Bonjour ' + first_name + ',' if first_name else 'Bonjour,'}\n\n"
        f"Pour choisir un nouveau mot de passe Moina, ouvrez ce lien (valable 1 heure) :\n{link}\n\n"
        "Si vous n'avez rien demandé, ignorez cet e-mail.\n\n— L'équipe Moina"
    )
    return "Moina : réinitialiser votre mot de passe", html, text
