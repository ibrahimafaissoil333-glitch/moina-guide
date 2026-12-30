"""Réglages des tests : base PostgreSQL vide, tables créées par Django, secrets factices."""

import os

os.environ["MOINA_MANAGE_TABLES"] = "1"
os.environ.setdefault("SESSION_SECRET", "compat-secret")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgres://postgres@localhost:5432/moina_test")
for name in ("BREVO_API_KEY", "RESEND_API_KEY", "VAPID_PRIVATE_KEY", "VAPID_PUBLIC_KEY"):
    os.environ.pop(name, None)
os.environ["ADMIN_CODE"] = "Admin-Test-2026"
os.environ["RECOVERY_CODE"] = "SECOURS-TEST-1"

from .settings import *  # noqa: E402, F403
