from django.conf import settings
from django.db import models
from django.utils import timezone

from core.http import iso


class User(models.Model):
    """Compte Moina (table ``users``). Ce n'est pas le modèle d'authentification de Django :
    l'application gère ses propres comptes, avec les mêmes données que la première version."""

    id = models.TextField(primary_key=True)
    email = models.TextField(unique=True)
    first_name = models.TextField(default="")
    last_name = models.TextField(default="")
    pass_hash = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)
    premium = models.BooleanField(default=False)
    premium_until = models.DateTimeField(null=True, blank=True)
    blocked = models.BooleanField(default=False)
    device = models.TextField(default="")
    seen_notice = models.TextField(default="")

    class Meta:
        db_table = "users"
        managed = settings.MOINA_MANAGE_TABLES

    def __str__(self):
        return self.email

    def public(self) -> dict:
        """Ce que l'application reçoit d'un compte (jamais le mot de passe)."""
        return {
            "id": self.id,
            "fn": self.first_name,
            "ln": self.last_name,
            "em": self.email,
            "created": iso(self.created_at),
            "last": iso(self.last_seen),
            "premium": self.premium,
            "until": iso(self.premium_until),
            "blocked": self.blocked,
            "device": self.device,
            "seenNotice": self.seen_notice,
        }


class PasswordReset(models.Model):
    """Lien « mot de passe oublié » : seul le haché SHA-256 du jeton est stocké, valable 1 heure."""

    token_hash = models.TextField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column="user_id", db_constraint=False)
    expires = models.DateTimeField()

    class Meta:
        db_table = "pw_reset"
        managed = settings.MOINA_MANAGE_TABLES
