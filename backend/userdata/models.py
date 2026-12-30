from django.conf import settings
from django.db import models
from django.utils import timezone

from accounts.models import User


class UserState(models.Model):
    """Toutes les données d'un compte (liste, photos, rappels, médicaments, historique), en JSON."""

    user = models.OneToOneField(User, primary_key=True, on_delete=models.CASCADE, db_column="user_id")
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "user_state"
        managed = settings.MOINA_MANAGE_TABLES
