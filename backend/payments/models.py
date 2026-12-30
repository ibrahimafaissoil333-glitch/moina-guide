from django.conf import settings
from django.db import models
from django.utils import timezone

from accounts.models import User
from core.http import iso


class Payment(models.Model):
    """Paiement déclaré par un client (carte Stripe, PayPal ou virement), validé ensuite par l'admin."""

    id = models.TextField(primary_key=True)
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, db_column="user_id")
    name = models.TextField(default="")
    email = models.TextField(default="")
    method = models.TextField()
    amount = models.TextField()
    reference = models.TextField(default="")
    status = models.TextField(default="pending")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "payments"
        managed = settings.MOINA_MANAGE_TABLES

    def public(self, admin: bool = False) -> dict:
        out = {
            "id": self.id,
            "uid": self.user_id,
            "method": self.method,
            "amount": self.amount,
            "ref": self.reference,
            "status": self.status,
            "at": iso(self.created_at),
        }
        if admin:
            out.update(name=self.name, email=self.email)
        return out
