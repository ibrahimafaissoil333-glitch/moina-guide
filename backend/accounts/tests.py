import re

from accounts.models import PasswordReset, User
from core.security import check_password


def test_signup_login_profile(api):
    r = api.post("/api/auth?action=signup", {"email": " Lea@Example.fr ", "password": "motdepasse1", "fn": "Léa"})
    assert r.status_code == 200 and r.json_body["user"]["em"] == "lea@example.fr"
    assert "pass_hash" not in r.json_body["user"]
    assert api.post("/api/auth?action=signup", {"email": "lea@example.fr", "password": "motdepasse1"}).status_code == 409

    r = api.post("/api/auth?action=login", {"email": "lea@example.fr", "password": "motdepasse1", "device": "iPhone"})
    assert r.status_code == 200
    api.token = r.json_body["token"]
    me = api.get("/api/auth").json_body["user"]
    assert me["fn"] == "Léa" and me["device"] == "iPhone"
    assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$", me["created"])  # même format de date qu'avant


def test_signup_validation(api):
    assert api.post("/api/auth?action=signup", {"email": "pas-un-email", "password": "motdepasse1"}).status_code == 400
    assert api.post("/api/auth?action=signup", {"email": "a@b.fr", "password": "court"}).status_code == 400
    assert api.post("/api/auth?action=signup", {"email": "a@b.fr", "password": "x" * 201}).status_code == 400


def test_wrong_password_and_blocked(api, user):
    assert api.post("/api/auth?action=login", {"email": user.email, "password": "faux"}).status_code == 401
    User.objects.filter(id=user.id).update(blocked=True)
    assert api.post("/api/auth?action=login", {"email": user.email, "password": "motdepasse1"}).status_code == 403


def test_session_required(api):
    assert api.get("/api/auth").status_code == 401
    api.token = "faux.jeton"
    assert api.get("/api/auth").status_code == 401


def test_login_brute_force_blocked(api, user):
    for _ in range(15):
        assert api.post("/api/auth?action=login", {"email": user.email, "password": "faux"}).status_code == 401
    r = api.post("/api/auth?action=login", {"email": user.email, "password": "motdepasse1"})
    assert r.status_code == 429
    api.ip = "10.9.9.9"  # une autre adresse n'est pas bloquée
    assert api.post("/api/auth?action=login", {"email": user.email, "password": "motdepasse1"}).status_code == 200


def test_update_profile_and_password(logged, user):
    r = logged.patch("/api/auth", {"fn": "Awa-Marie", "seenNotice": "v2"})
    assert r.json_body["user"]["fn"] == "Awa-Marie" and r.json_body["user"]["seenNotice"] == "v2"
    assert logged.patch("/api/auth", {"password": "faux", "newPassword": "nouveau123"}).status_code == 401
    assert logged.patch("/api/auth", {"password": "motdepasse1", "newPassword": "court"}).status_code == 400
    assert logged.patch("/api/auth", {"password": "motdepasse1", "newPassword": "nouveau123"}).status_code == 200
    assert check_password("nouveau123", User.objects.get(id=user.id).pass_hash)


def test_forgot_and_recover(api, user, no_network):
    r = api.post("/api/auth?action=forgot", {"email": user.email, "redirect": "https://moina-guide.fr/"})
    assert r.status_code == 200 and len(no_network["mails"]) == 1
    to, _subject, _html, text = no_network["mails"][0]
    assert to == user.email and "Awa" in text
    token = re.search(r"access_token=(mr_[0-9a-f]{64})", text).group(1)
    assert PasswordReset.objects.count() == 1 and token[3:] not in str(PasswordReset.objects.first().token_hash)

    r = api.post("/api/auth?action=recover", {"access_token": token, "password": "tout-nouveau"})
    assert r.status_code == 200 and r.json_body["token"]
    assert check_password("tout-nouveau", User.objects.get(id=user.id).pass_hash)
    # le lien ne sert qu'une fois
    assert api.post("/api/auth?action=recover", {"access_token": token, "password": "encore-un"}).status_code == 401


def test_forgot_does_not_reveal_accounts(api, no_network):
    r = api.post("/api/auth?action=forgot", {"email": "inconnue@example.fr"})
    assert r.status_code == 200 and r.json_body == {"ok": True} and no_network["mails"] == []


def test_forgot_ignores_foreign_redirect(api, user, no_network):
    api.post("/api/auth?action=forgot", {"email": user.email, "redirect": "https://pirate.example.com/"})
    assert "https://moina-guide.fr/#type=recovery" in no_network["mails"][0][3]


def test_cors(api):
    r = api.call("OPTIONS", "/api/auth")
    assert r.status_code == 204 and r["Access-Control-Allow-Origin"] == "https://moina-guide.fr"
    r = api.call("OPTIONS", "/api/auth", HTTP_ORIGIN="https://pirate.example.com")
    assert "Access-Control-Allow-Origin" not in r


def test_reset_link_cannot_point_to_another_site(api, user, no_network):
    """Attaque : demander un lien pour la victime, qui pointerait vers le site du pirate."""
    api.post("/api/auth?action=forgot", {"email": user.email, "redirect": "https://site-du-pirate.vercel.app/"})
    text = no_network["mails"][0][3]
    assert "site-du-pirate" not in text and "https://moina-guide.fr/#type=recovery" in text


def test_password_change_logs_out_other_devices(api, user):
    phone = api.post("/api/auth?action=login", {"email": user.email, "password": "motdepasse1"}).json_body["token"]
    laptop = api.post("/api/auth?action=login", {"email": user.email, "password": "motdepasse1"}).json_body["token"]
    api.token = laptop
    r = api.patch("/api/auth", {"password": "motdepasse1", "newPassword": "nouveau-mdp-1"})
    assert r.status_code == 200 and r.json_body["token"]
    api.token = r.json_body["token"]
    assert api.get("/api/auth").status_code == 200  # l'appareil qui a changé reste connecté
    api.token = phone
    assert api.get("/api/auth").status_code == 401  # les autres sont déconnectés


def test_reset_logs_out_everywhere(api, user, no_network):
    old = api.post("/api/auth?action=login", {"email": user.email, "password": "motdepasse1"}).json_body["token"]
    api.post("/api/auth?action=forgot", {"email": user.email})
    token = re.search(r"access_token=(mr_[0-9a-f]{64})", no_network["mails"][0][3]).group(1)
    assert api.post("/api/auth?action=recover", {"access_token": token, "password": "tout-nouveau"}).status_code == 200
    api.token = old
    assert api.get("/api/auth").status_code == 401


def test_forged_token_payload_rejected(api, user):
    import base64

    fake = base64.urlsafe_b64encode(b'{"u":"u-test","e":99999999999999}').rstrip(b"=").decode()
    api.token = fake + ".signature-inventee"
    assert api.get("/api/auth").status_code == 401
