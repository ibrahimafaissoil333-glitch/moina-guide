"""Routes de l'API : mêmes adresses que la première version, l'application n'a rien à changer."""

from django.conf import settings
from django.urls import re_path

from accounts.views import auth
from appconfig.views import admin, config
from payments.views import payments
from reminders.views import cron, push
from userdata.views import state

urlpatterns = [
    re_path(r"^api/auth/?$", auth),
    re_path(r"^api/state/?$", state),
    re_path(r"^api/config/?$", config),
    re_path(r"^api/admin/?$", admin),
    re_path(r"^api/payments/?$", payments),
    re_path(r"^api/push/?$", push),
    re_path(r"^api/cron/?$", cron),
]

# En local (DJANGO_DEBUG=1), Django sert aussi l'application elle-même (dossier public/) :
# un seul « python manage.py runserver » suffit pour tout essayer. En production, c'est Vercel qui la sert.
if settings.DEBUG:
    from django.views.static import serve

    PUBLIC = settings.BASE_DIR.parent / "public"
    urlpatterns += [
        re_path(r"^$", serve, {"document_root": PUBLIC, "path": "index.html"}),
        re_path(r"^(?P<path>(?!api/).+)$", serve, {"document_root": PUBLIC}),
    ]
