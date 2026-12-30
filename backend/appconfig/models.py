from django.conf import settings
from django.db import models
from django.utils import timezone


class AppConfig(models.Model):
    """Réglages de l'application, par clé : ``app`` (contenu public) et ``admin_code_hash`` (secret)."""

    key = models.TextField(primary_key=True)
    value = models.JSONField()
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "app_config"
        managed = settings.MOINA_MANAGE_TABLES

    @classmethod
    def get(cls, key, default=None):
        row = cls.objects.filter(key=key).first()
        return row.value if row else default
