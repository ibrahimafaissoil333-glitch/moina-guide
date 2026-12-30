from userdata.models import UserState


def test_state_roundtrip(logged, user):
    assert logged.get("/api/state").json_body == {"data": None}
    data = {"proto": {"checked": {"a": 1}, "reminders": []}, "meds": {"meds": []}}
    assert logged.put("/api/state", {"data": data}).status_code == 200
    r = logged.get("/api/state").json_body
    assert r["data"] == data and r["updated"].endswith("Z")
    logged.put("/api/state", {"data": {"x": 2}})
    assert UserState.objects.get(user_id=user.id).data == {"x": 2}


def test_state_needs_login(api):
    assert api.get("/api/state").status_code == 401


def test_state_too_big(logged):
    assert logged.put("/api/state", {"data": {"photo": "x" * 5_000_001}}).status_code == 413
