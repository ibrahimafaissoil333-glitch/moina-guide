"""Réglages Django de Moina-guide.

L'API est sans état côté serveur : pas de cookies, pas de sessions Django.
L'authentification se fait par jeton signé (en-tête Authorization: Bearer …),
compatible avec les jetons déjà émis par l'ancienne version Node.js.
"""

import hashlib
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# Clé de session de l'application (signe les jetons de connexion). Obligatoire en production.
SESSION_SECRET = os.environ.get("SESSION_SECRET", "")

# Django demande sa propre clé : on la dérive de SESSION_SECRET pour n'avoir qu'un seul secret à gérer.
SECRET_KEY = (
    os.environ.get("DJANGO_SECRET_KEY")
    or hashlib.sha256(("django:" + (SESSION_SECRET or "dev-only-not-secret")).encode()).hexdigest()
)

DEBUG = os.environ.get("DJANGO_DEBUG") == "1"

ALLOWED_HOSTS = ["moina-guide.fr", "www.moina-guide.fr", ".vercel.app", "localhost", "127.0.0.1", "testserver"]

INSTALLED_APPS = [
    "core",
    "accounts",
    "userdata",
    "appconfig",
    "payments",
    "reminders",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "moina.urls"
WSGI_APPLICATION = "moina.wsgi.application"
APPEND_SLASH = False

# Base Neon (PostgreSQL). Connexion courte : chaque appel serverless ouvre et ferme sa connexion.
DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("DATABASE_URL", "postgres://postgres@localhost:5432/moina"),
        conn_max_age=0,
    )
}

# Les tables existent déjà dans Neon (créées par la première version) : Django les utilise telles quelles
# et ne les modifie jamais. Pour les tests, on les laisse créer par Django dans une base vide.
MOINA_MANAGE_TABLES = os.environ.get("MOINA_MANAGE_TABLES") == "1"

USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "fr-fr"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Les données d'un compte (photos comprises) peuvent peser plusieurs Mo.
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

ALLOWED_ORIGINS = ["https://moina-guide.fr", "https://www.moina-guide.fr", "https://moina-guide.vercel.app"]
ALLOWED_ORIGIN_RE = r"^https://moina-guide-[a-z0-9-]+-cm-b19e\.vercel\.app$"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

# Mêmes en-têtes que le reste du site (voir vercel.json).
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CONTENT_TYPE_NOSNIFF = True
