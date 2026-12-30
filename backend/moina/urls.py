"""Routes de l'API : mêmes adresses que la première version, l'application n'a rien à changer."""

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
