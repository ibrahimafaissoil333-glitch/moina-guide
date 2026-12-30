"""``/api/auth`` : inscription, connexion, mot de passe oublié, profil."""

import hashlib
import logging
import re
import secrets
from datetime import timedelta

from django.db import transaction

from core import ratelimit
from core.http import action_of, api, body_json, now_utc, reply
from core.mail import send_mail
from core.security import check_password, hash_password, make_token, random_id, waste_time_like_a_check

from .auth import current_user
from .emails import reset_email
from .models import PasswordReset, User

log = logging.getLogger("moina")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Seules les adresses de Moina peuvent recevoir un lien de réinitialisation (sinon un pirate pourrait le détourner).
OK_REDIRECT = re.compile(
    r"^https://((www\.)?moina-guide\.fr|moina-guide\.vercel\.app|moina-guide-[a-z0-9-]+-cm-b19e\.vercel\.app)/?$"
)
LIMITS = {"login": 15, "signup": 8, "forgot": 8, "recover": 8}
SESSION_EXPIRED = "Session expirée. Reconnectez-vous."
LINK_EXPIRED = "Ce lien a expiré ou a déjà servi. Redemandez un e-mail « Mot de passe oublié »."
SUSPENDED = "Ce compte est suspendu. Contactez Moina."


def text(value, limit: int) -> str:
    return ("" if value is None else str(value))[:limit]


def logged_in(user: User, device=None) -> dict:
    user.last_seen = now_utc()
    user.device = text(device or user.device, 30)
    user.save(update_fields=["last_seen", "device"])
    return {"token": make_token(user.id, user.pass_hash), "user": user.public()}


@api
def auth(request):
    action = action_of(request)
    if request.method == "POST" and action in LIMITS:
        if ratelimit.too_many(request, f"auth-{action}", LIMITS[action], 15):
            return reply(429, {"error": "Trop d'essais. Réessayez dans 15 minutes."})
        handler = {"signup": signup, "login": login, "forgot": forgot, "recover": recover}[action]
        return handler(request, body_json(request))

    me = current_user(request)
    if not me:
        return reply(401, {"error": SESSION_EXPIRED})
    if request.method == "GET":
        me.last_seen = now_utc()
        me.save(update_fields=["last_seen"])
        return reply(200, {"user": me.public()})
    if request.method == "PATCH":
        return update_profile(request, me, body_json(request))
    return reply(405, {"error": "Méthode non prise en charge."})


def signup(request, b):
    email = text(b.get("email"), 1000).strip().lower()
    password = text(b.get("password"), 1000)
    if len(email) > 200 or len(password) > 200:
        return reply(400, {"error": "Données trop longues."})
    if not EMAIL_RE.match(email):
        return reply(400, {"error": "Adresse e-mail invalide."})
    if len(password) < 8:
        return reply(400, {"error": "Le mot de passe doit faire 8 caractères minimum."})
    if User.objects.filter(email=email).exists():
        return reply(409, {"error": "Un compte existe déjà avec cette adresse. Connectez-vous."})
    user = User.objects.create(
        id=random_id("u"),
        email=email,
        pass_hash=hash_password(password),
        first_name=text(b.get("fn"), 60),
        last_name=text(b.get("ln"), 60),
        device=text(b.get("device"), 30),
    )
    return reply(200, {"token": make_token(user.id, user.pass_hash), "user": user.public()})


def login(request, b):
    email = text(b.get("email"), 1000).strip().lower()
    user = User.objects.filter(email=email).first()
    if not user:
        waste_time_like_a_check(text(b.get("password"), 1000))
    if not user or not check_password(text(b.get("password"), 1000), user.pass_hash):
        return reply(401, {"error": "E-mail ou mot de passe incorrect."})
    ratelimit.clear(request, "auth-login")
    if user.blocked:
        return reply(403, {"error": SUSPENDED})
    return reply(200, logged_in(user, b.get("device")))


def forgot(request, b):
    """Envoie un lien de réinitialisation. La réponse est toujours la même (on ne révèle pas qui a un compte)."""
    email = text(b.get("email"), 1000).strip().lower()
    user = User.objects.filter(email=email).first() if len(email) <= 200 and EMAIL_RE.match(email) else None
    if user and not user.blocked:
        raw = secrets.token_hex(32)
        with transaction.atomic():
            PasswordReset.objects.filter(user=user).delete()
            PasswordReset.objects.filter(expires__lt=now_utc()).delete()
            PasswordReset.objects.create(
                token_hash=hashlib.sha256(raw.encode()).hexdigest(), user=user, expires=now_utc() + timedelta(hours=1)
            )
        redirect = text(b.get("redirect"), 200)
        base = redirect.rstrip("/") + "/" if OK_REDIRECT.match(redirect) else "https://moina-guide.fr/"
        subject, html, plain = reset_email(user.first_name, f"{base}#type=recovery&access_token=mr_{raw}")
        status = send_mail(email, subject, html, plain)
        if status != "sent":
            log.warning("reset mail: %s", status)
    return reply(200, {"ok": True})


def recover(request, b):
    """Le lien de l'e-mail : la personne choisit un nouveau mot de passe et est connectée."""
    token = text(b.get("access_token"), 200)
    password = text(b.get("password"), 1000)
    if len(password) < 8:
        return reply(400, {"error": "Le mot de passe doit faire 8 caractères minimum."})
    if not re.fullmatch(r"mr_[0-9a-f]{64}", token):
        return reply(401, {"error": LINK_EXPIRED})
    digest = hashlib.sha256(token[3:].encode()).hexdigest()
    with transaction.atomic():
        reset = PasswordReset.objects.select_for_update().filter(token_hash=digest).first()
        if reset:
            reset.delete()  # un lien ne sert qu'une fois
    if not reset or reset.expires < now_utc():
        return reply(401, {"error": LINK_EXPIRED})
    user = User.objects.filter(id=reset.user_id).first()
    if not user:
        return reply(401, {"error": "Lien invalide. Redemandez un e-mail."})
    if user.blocked:
        return reply(403, {"error": SUSPENDED})
    user.pass_hash = hash_password(password)
    user.save(update_fields=["pass_hash"])
    return reply(200, logged_in(user, b.get("device")))


def update_profile(request, me: User, b):
    if "fn" in b:
        me.first_name = text(b["fn"], 60)
    if "ln" in b:
        me.last_name = text(b["ln"], 60)
    if "seenNotice" in b:
        me.seen_notice = text(b["seenNotice"], 40)
    if "newPassword" in b:
        if ratelimit.too_many(request, "auth-pw", 8, 15):
            return reply(429, {"error": "Trop d'essais. Réessayez dans 15 minutes."})
        if not check_password(text(b.get("password"), 1000), me.pass_hash):
            return reply(401, {"error": "Mot de passe actuel incorrect."})
        if len(text(b["newPassword"], 1000)) < 8:
            return reply(400, {"error": "8 caractères minimum."})
        me.pass_hash = hash_password(text(b["newPassword"], 1000))
    me.save(update_fields=["first_name", "last_name", "seen_notice", "pass_hash"])
    out = {"user": me.public()}
    if "newPassword" in b:
        out["token"] = make_token(me.id, me.pass_hash)  # les autres appareils sont déconnectés, pas celui-ci
    return reply(200, out)
