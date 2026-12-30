from core.security import read_token

from .models import User


def current_user(request):
    """Compte connecté d'après l'en-tête ``Authorization: Bearer <jeton>``, ou None."""
    header = request.headers.get("Authorization", "")
    uid = read_token(header[7:]) if header.startswith("Bearer ") else None
    if not uid:
        return None
    user = User.objects.filter(id=uid).first()
    return user if user and not user.blocked else None
