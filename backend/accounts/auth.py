import hmac

from core.security import password_fingerprint, read_claims

from .models import User


def current_user(request):
    """Compte connecté d'après l'en-tête ``Authorization: Bearer <jeton>``, ou None.

    Un jeton émis avant un changement de mot de passe n'est plus accepté.
    """
    header = request.headers.get("Authorization", "")
    claims = read_claims(header[7:]) if header.startswith("Bearer ") else None
    if not claims or not claims.get("u"):
        return None
    user = User.objects.filter(id=str(claims["u"])).first()
    if not user or user.blocked:
        return None
    fp = claims.get("p")
    if fp is not None and not hmac.compare_digest(str(fp), password_fingerprint(user.pass_hash)):
        return None
    return user
