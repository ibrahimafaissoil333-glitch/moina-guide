from datetime import UTC, datetime

from accounts.models import User
from appconfig.models import AppConfig
from appconfig.views import add_months, next_until
from payments.models import Payment

CODE = "Admin-Test-2026"


def test_public_config_hides_secrets(api):
    AppConfig.objects.create(key="app", value={"tip": "Bonjour", "code": "secret", "recovery": "x", "pay": {"price": 4}})
    AppConfig.objects.create(key="admin_code_hash", value="scrypt$a$b")
    cfg = api.get("/api/config").json_body["config"]
    assert cfg == {"tip": "Bonjour", "pay": {"price": 4}}


def test_config_write_needs_admin(api):
    assert api.put("/api/config", {"config": {"tip": "x"}}).status_code == 403
    api.admin_code = CODE
    assert api.put("/api/config", {"config": {"tip": "Nouveau", "code": "ne-doit-pas-rester"}}).status_code == 200
    assert AppConfig.get("app") == {"tip": "Nouveau"}


def test_admin_code_lockout(api):
    api.admin_code = "mauvais-code"
    for _ in range(8):
        assert api.get("/api/admin?action=check").status_code == 403
    api.admin_code = CODE  # même le bon code est refusé pendant 30 min depuis cette adresse
    assert api.get("/api/admin?action=check").status_code == 403
    api.ip = "10.1.1.1"
    assert api.get("/api/admin?action=check").status_code == 200


def test_change_and_reset_admin_code(api):
    api.admin_code = CODE
    assert api.post("/api/admin?action=code", {"code": "court"}).status_code == 400
    assert api.post("/api/admin?action=code", {"code": "Nouveau-Code-99"}).status_code == 200
    assert api.get("/api/admin?action=check").status_code == 403  # l'ancien code ne marche plus
    api.admin_code = "Nouveau-Code-99"
    assert api.get("/api/admin?action=check").status_code == 200
    api.admin_code = None
    assert api.post("/api/admin?action=reset", {"recovery": "faux", "code": "Encore-Un-Code"}).status_code == 403
    assert api.post("/api/admin?action=reset", {"recovery": "secours-test-1", "code": "Encore-Un-Code"}).status_code == 200
    api.admin_code = "Encore-Un-Code"
    assert api.get("/api/admin?action=check").status_code == 200


def test_admin_users(api, user):
    api.admin_code = CODE
    assert [u["em"] for u in api.get("/api/admin?action=users").json_body["users"]] == [user.email]
    r = api.patch("/api/admin?action=user", {"id": user.id, "premium": True, "until": "2027-03-01", "fn": "A"})
    assert r.json_body["user"]["premium"] is True and r.json_body["user"]["until"] == "2027-03-01T00:00:00.000Z"
    assert api.patch("/api/admin?action=user", {"id": "nope"}).status_code == 404
    assert api.delete(f"/api/admin?action=user&id={user.id}").status_code == 200
    assert not User.objects.exists()


def test_validate_payment_gives_premium(api, logged, user):
    AppConfig.objects.create(key="app", value={"pay": {"price": "4,99", "plan": "mois"}})
    r = logged.post("/api/payments", {"method": "paypal", "ref": "PP-1"})
    pay_id = r.json_body["id"]
    assert logged.post("/api/payments", {"method": "bank"}).json_body["id"] == pay_id  # pas de doublon en attente
    assert logged.post("/api/payments", {"method": "bitcoin"}).status_code == 400
    assert Payment.objects.get(id=pay_id).amount == "4,99"

    admin = type(api)()
    admin.admin_code = CODE
    assert admin.get("/api/admin?action=payments").json_body["payments"][0]["email"] == user.email
    r = admin.patch("/api/admin?action=payment", {"id": pay_id, "status": "ok"})
    assert r.json_body["user"]["premium"] is True and r.json_body["user"]["until"]
    assert logged.get("/api/payments").json_body["payments"][0]["status"] == "ok"


def test_next_until():
    assert next_until(None, "unique") is None
    future = datetime(2099, 1, 31, tzinfo=UTC)
    assert next_until(future, "mois") == datetime(2099, 2, 28, tzinfo=UTC)
    assert next_until(future, "an") == datetime(2100, 1, 31, tzinfo=UTC)
    assert add_months(datetime(2026, 12, 15, tzinfo=UTC), 1).month == 1


def test_admin_code_distributed_attack(api):
    """Attaque depuis beaucoup d'adresses : au-delà de 40 erreurs en 30 min, l'admin est verrouillé pour tous."""
    api.admin_code = "mauvais-code"
    for i in range(41):
        api.ip = f"10.2.{i}.1"
        assert api.get("/api/admin?action=check").status_code == 403
    api.ip = "10.3.3.3"
    api.admin_code = CODE
    assert api.get("/api/admin?action=check").status_code == 403
