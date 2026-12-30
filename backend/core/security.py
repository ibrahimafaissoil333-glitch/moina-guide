"""Mots de passe et jetons de connexion.

Les formats sont identiques à ceux de la première version (Node.js), pour que
les mots de passe déjà enregistrés et les sessions déjà ouvertes restent valables :

- mot de passe : ``scrypt$<sel hex>$<clé dérivée hex>`` (N=16384, r=8, p=1, 64 octets) ;
- jeton : ``<base64url(JSON {"u": id, "e": expiration ms})>.<HMAC-SHA256 base64url>``.

Les nouveaux jetons portent aussi ``"p"``, une empreinte du mot de passe : changer ou réinitialiser
le mot de passe déconnecte donc tous les autres appareils.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

from django.conf import settings

SCRYPT = {"n": 16384, "r": 8, "p": 1, "dklen": 64}
TOKEN_DAYS = 60


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=salt.encode(), **SCRYPT)
    return f"scrypt${salt}${key.hex()}"


def check_password(password: str, stored: str) -> bool:
    parts = str(stored or "").split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    key = hashlib.scrypt(str(password).encode(), salt=parts[1].encode(), **SCRYPT)
    return len(key) == len(expected) and hmac.compare_digest(key, expected)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(data: str) -> str:
    return _b64(hmac.new(settings.SESSION_SECRET.encode(), data.encode(), hashlib.sha256).digest())


def password_fingerprint(pass_hash: str) -> str:
    return _b64(hmac.new(settings.SESSION_SECRET.encode(), ("pw:" + pass_hash).encode(), hashlib.sha256).digest())[:16]


def make_token(user_id: str, pass_hash: str | None = None) -> str:
    claims = {"u": user_id, "e": int(time.time() * 1000) + TOKEN_DAYS * 86_400_000}
    if pass_hash:
        claims["p"] = password_fingerprint(pass_hash)
    payload = json.dumps(claims, separators=(",", ":"))
    data = _b64(payload.encode())
    return f"{data}.{_sign(data)}"


def read_claims(token: str):
    """Contenu du jeton s'il est authentique et non expiré, sinon None."""
    if not settings.SESSION_SECRET or "." not in token:
        return None
    data, _, sig = token.partition(".")
    if not data or not sig or not hmac.compare_digest(_sign(data), sig):
        return None
    try:
        obj = json.loads(_unb64(data))
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("e"), int | float) or obj["e"] <= time.time() * 1000:
        return None
    return obj


def read_token(token: str):
    """Identifiant du compte si le jeton est valide et non expiré, sinon None."""
    claims = read_claims(token)
    return claims.get("u") if claims else None


def ack_signature(user_id: str, rem_id: str, day: str) -> str:
    """Signature qui permet d'arrêter un rappel depuis la notification, sans être connectée."""
    key = (settings.SESSION_SECRET or "x").encode()
    return hmac.new(key, f"{user_id}|{rem_id}|{day}".encode(), hashlib.sha256).hexdigest()[:32]


DUMMY_HASH = "scrypt$00000000000000000000000000000000$" + "00" * 64


def waste_time_like_a_check(password: str) -> None:
    """Même durée qu'une vraie vérification : on ne révèle pas si une adresse a un compte."""
    check_password(password, DUMMY_HASH)


def random_id(prefix: str, nbytes: int = 8) -> str:
    return prefix + secrets.token_hex(nbytes)
