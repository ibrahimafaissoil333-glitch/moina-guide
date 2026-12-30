from django.conf import settings
from django.db import models


class RateLimit(models.Model):
    """Compteur d'essais par clé (« action:adresse IP ») pour bloquer les attaques par force brute."""

    k = models.TextField(primary_key=True)
    n = models.IntegerField(default=0)
    since = models.DateTimeField()

    class Meta:
        db_table = "rate_limit"
        managed = settings.MOINA_MANAGE_TABLES
