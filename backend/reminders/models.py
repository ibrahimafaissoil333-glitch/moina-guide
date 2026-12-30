from django.conf import settings
from django.db import models
from django.db.models.functions import Now
from django.utils import timezone

from accounts.models import User


class ReminderSent(models.Model):
    """Trace d'un rappel envoyé un jour donné : évite les doublons, compte les répétitions, note l'arrêt."""

    pk = models.CompositePrimaryKey("user_id", "rem_id", "day")
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column="user_id")
    rem_id = models.TextField()
    day = models.DateField()
    sent_at = models.DateTimeField(default=timezone.now, db_default=Now())
    status = models.TextField(null=True, blank=True)
    count = models.IntegerField(default=1, db_default=1)
    last_at = models.DateTimeField(default=timezone.now, db_default=Now())
    acked = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = "reminder_sent"
        managed = settings.MOINA_MANAGE_TABLES


class PushSubscription(models.Model):
    """Abonnement Web Push d'un téléphone ou d'un ordinateur (notifications de l'application installée)."""

    endpoint = models.TextField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column="user_id")
    keys = models.JSONField()
    device = models.TextField(default="")
    created_at = models.DateTimeField(default=timezone.now)
    last_ok = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "push_subs"
        managed = settings.MOINA_MANAGE_TABLES
