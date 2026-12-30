import json

import pytest
from django.test import Client

from accounts.models import User
from core.security import hash_password, make_token

ORIGIN = "https://moina-guide.fr"


class Api:
    """Petit client JSON pour appeler l'API comme le fait l'application."""

    def __init__(self):
        self.c = Client(HTTP_ORIGIN=ORIGIN, REMOTE_ADDR="10.0.0.1")
        self.token = None
        self.admin_code = None
        self.ip = "10.0.0.1"

    def call(self, method, path, body=None, **extra):
        headers = {"HTTP_X_FORWARDED_FOR": self.ip}
        if self.token:
            headers["HTTP_AUTHORIZATION"] = "Bearer " + self.token
        if self.admin_code:
            headers["HTTP_X_ADMIN_CODE"] = self.admin_code
        headers.update(extra)
        data = json.dumps(body) if body is not None else None
        res = getattr(self.c, method.lower())(path, data=data, content_type="application/json", **headers)
        res.json_body = json.loads(res.content) if res.content else None
        return res

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, body or {}, **kw)

    def put(self, path, body=None, **kw):
        return self.call("PUT", path, body or {}, **kw)

    def patch(self, path, body=None, **kw):
        return self.call("PATCH", path, body or {}, **kw)

    def delete(self, path, body=None, **kw):
        return self.call("DELETE", path, body or {}, **kw)


@pytest.fixture
def api(db):
    return Api()


@pytest.fixture
def user(db):
    return User.objects.create(
        id="u-test", email="awa@example.fr", first_name="Awa", last_name="D", pass_hash=hash_password("motdepasse1")
    )


@pytest.fixture
def logged(api, user):
    api.token = make_token(user.id)
    return api


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Aucun vrai e-mail ni vraie notification pendant les tests : on les capture."""
    sent = {"mails": [], "pushes": []}
    monkeypatch.setattr("accounts.views.send_mail", lambda *a: sent["mails"].append(a) or "sent")
    monkeypatch.setattr("reminders.views.send_mail", lambda *a: sent["mails"].append(a) or "sent")
    monkeypatch.setattr("reminders.views.send_push", lambda uid, payload: sent["pushes"].append((uid, payload)) or 1)
    return sent
