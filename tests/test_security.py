import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(c, user, pw):
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def new_client():
    return TestClient(app)


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    for h in ("content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy"):
        assert h in r.headers
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


def test_staff_endpoints_need_login(client):
    c = new_client()
    assert c.get("/api/officer/questions").status_code == 401
    assert c.get("/api/admin/users").status_code == 401
    assert c.get("/api/planner/summary").status_code == 401


def test_wrong_password_and_sql_injection_attempt():
    c = new_client()
    assert c.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "admin' OR '1'='1", "password": "x' OR '1'='1"}).status_code == 401


def test_lockout_after_five_failures():
    c = new_client()
    for _ in range(5):
        c.post("/api/auth/login", json={"username": "nutrition", "password": "bad-password"})
    r = c.post("/api/auth/login", json={"username": "nutrition", "password": "Nutrition1234"})
    assert r.status_code == 401  # locked even with the right password


def test_cookie_flags_and_csrf_required():
    c = new_client()
    r = c.post("/api/auth/login", json={"username": "planner", "password": "Planner12345"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    csrf = r.json()["csrf_token"]
    # State change without the CSRF header is refused
    assert c.post("/api/officer/advisories", json={"district_id": "krishna", "title": "Seed camp", "body": "Seeds at KVK"}).status_code == 403
    ok = c.post("/api/officer/advisories", json={"district_id": "krishna", "title": "Seed camp", "body": "Seeds at KVK"}, headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 200


def test_roles_are_enforced():
    c = new_client()
    csrf = login(c, "officer.krishna", "Krishna12345")
    assert c.get("/api/admin/users").status_code == 403
    assert c.get("/api/planner/validation").status_code == 403
    # Officer cannot post an advisory for another district
    r = c.post("/api/officer/advisories", json={"district_id": "kachchh", "title": "Hello", "body": "Other district"}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 403


def test_farmer_question_flow_and_district_isolation():
    farmer = new_client()
    bad = farmer.post("/api/questions", json={"district_id": "krishna", "phone": "12345", "question": "Help", "consent": True})
    assert bad.status_code == 422
    no_consent = farmer.post("/api/questions", json={"district_id": "krishna", "phone": "9876543210", "question": "Which crop?", "consent": False})
    assert no_consent.status_code == 422
    r = farmer.post("/api/questions", json={"district_id": "krishna", "phone": "9876543210", "language": "te",
                                            "question": "<script>alert(1)</script> Which crop for salty land?", "consent": True})
    assert r.status_code == 200
    ref = r.json()["ref_code"]
    # Wrong last 4 digits do not reveal anything
    assert farmer.post("/api/questions/lookup", json={"ref_code": ref, "phone_last4": "0000"}).status_code == 404

    kr = new_client()
    csrf_kr = login(kr, "officer.krishna", "Krishna12345")
    qs = kr.get("/api/officer/questions").json()
    q = next(x for x in qs if x["ref_code"] == ref)
    assert q["phone_masked"].endswith("10") and "9876543210" not in str(qs)

    kc = new_client()
    csrf_kc = login(kc, "officer.kachchh", "Kachchh12345")
    assert all(x["ref_code"] != ref for x in kc.get("/api/officer/questions").json())
    assert kc.get(f"/api/officer/questions/{q['id']}").status_code == 403
    assert kc.post(f"/api/officer/questions/{q['id']}/reply", json={"reply": "hi"}, headers={"X-CSRF-Token": csrf_kc}).status_code == 403

    assert kr.post(f"/api/officer/questions/{q['id']}/reply", json={"reply": "Try CSR 27 rice; seed at KVK."}, headers={"X-CSRF-Token": csrf_kr}).status_code == 200
    phone = kr.post(f"/api/officer/questions/{q['id']}/phone", headers={"X-CSRF-Token": csrf_kr}).json()["phone"]
    assert phone == "9876543210"

    look = farmer.post("/api/questions/lookup", json={"ref_code": ref, "phone_last4": "3210"})
    assert look.status_code == 200 and look.json()["replies"][0]["reply_text"].startswith("Try CSR")

    admin = new_client()
    login(admin, "admin", "AdminPass1234")
    actions = [a["action"] for a in admin.get("/api/admin/audit").json()]
    assert "phone.view" in actions and "question.reply" in actions


def test_body_size_limit(client):
    r = client.post("/api/advice", content=b"x" * (70 * 1024), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_validation_rejects_bad_values(client):
    assert client.post("/api/advice", json={"district_id": "mars"}).status_code == 422
    assert client.post("/api/advice", json={"district_id": "krishna", "soil_ec": -3}).status_code == 422
    ok = client.post("/api/advice", json={"district_id": "krishna", "season": "kharif"})
    assert ok.status_code == 200 and ok.json()["crops"][0]["explain"]


def test_cross_site_post_blocked(client):
    r = client.post("/api/advice", json={"district_id": "krishna"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_logout_kills_session():
    c = new_client()
    csrf = login(c, "planner", "Planner12345")
    assert c.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert c.get("/api/planner/summary").status_code == 401


def test_login_rate_limit():
    c = new_client()
    codes = [c.post("/api/auth/login", json={"username": "ghost", "password": "x"}).status_code for _ in range(12)]
    assert 429 in codes


def test_regional_overview_and_schemes():
    anon = new_client()
    assert anon.get("/api/regions/india").status_code == 401
    c = new_client()
    login(c, "planner", "Planner12345")
    india = c.get("/api/regions/india").json()
    assert round(india["salt_kha"]["total"]) == 6727 and len(india["states"]) == 15
    assert c.get("/api/regions/state/AP?season=kharif").json()["districts"]
    assert c.get("/api/regions/state/XX").status_code == 400
    d = c.get("/api/regions/district/ramnad?season=kharif").json()
    assert d["schemes"] and all(s["reason"] and s["url"].startswith("https://") for s in d["schemes"])
    assert c.get("/api/regions/district/nowhere").status_code == 400
    assert len(c.get("/api/regions/schemes?season=rabi").json()["rows"]) == 19
