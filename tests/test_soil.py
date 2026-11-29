"""Soil test requests: farmer request and lookup, officer stages and results, district isolation."""
from fastapi.testclient import TestClient

from app.main import app
from app import soil


def login(c, user, pw):
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def test_soil_request_to_results_flow():
    farmer = TestClient(app)
    assert farmer.post("/api/soil/request", json={"district_id": "krishna", "phone": "9876500011", "consent": False}).status_code == 400
    r = farmer.post("/api/soil/request", json={"district_id": "krishna", "phone": "9876500011", "language": "te", "village": "Pedana",
                                               "crop": "rice", "season": "kharif", "salt_signs": "yes", "consent": True})
    assert r.status_code == 200, r.text
    ref = r.json()["ref_code"]
    assert ref.startswith("ST-")
    assert farmer.post("/api/soil/lookup", json={"ref_code": ref, "phone_last4": "0000"}).status_code == 404
    look = farmer.post("/api/soil/lookup", json={"ref_code": ref, "phone_last4": "0011"}).json()
    assert look["status"] == "requested" and look["results"] is None

    kc = TestClient(app)
    csrf_kc = login(kc, "officer.kachchh", "Kachchh12345")
    assert all(x["ref_code"] != ref for x in kc.get("/api/officer/soil?status=all").json()["items"])

    kr = TestClient(app)
    csrf = login(kr, "officer.krishna", "Krishna12345")
    data = kr.get("/api/officer/soil").json()
    item = next(x for x in data["items"] if x["ref_code"] == ref)
    assert data["counts"]["requested"] >= 1 and "phone" not in item
    sid = item["id"]
    assert kc.post(f"/api/officer/soil/{sid}/stage", json={"status": "visit_scheduled", "visit_date": "2026-12-02"}, headers={"X-CSRF-Token": csrf_kc}).status_code == 403
    assert kr.post(f"/api/officer/soil/{sid}/stage", json={"status": "visit_scheduled"}, headers={"X-CSRF-Token": csrf}).status_code == 400
    assert kr.post(f"/api/officer/soil/{sid}/stage", json={"status": "visit_scheduled", "visit_date": "2026-12-02"}, headers={"X-CSRF-Token": csrf}).status_code == 200
    assert kr.post(f"/api/officer/soil/{sid}/stage", json={"status": "sample_collected"}, headers={"X-CSRF-Token": csrf}).status_code == 200
    assert kr.post(f"/api/officer/soil/{sid}/results", json={"values": {"ph": 8}}, headers={"X-CSRF-Token": csrf}).status_code == 400
    ok = kr.post(f"/api/officer/soil/{sid}/results", json={"values": {"ec": 2.6, "ph": 8.4, "esp": 300, "oc": "0.42"}, "source": "card",
                                                         "note": "Apply gypsum before sowing"}, headers={"X-CSRF-Token": csrf})
    assert ok.status_code == 200
    assert ok.json()["values"] == {"ec": 2.6, "ph": 8.4, "oc": 0.42}   # ESP 300 is out of range and dropped
    look = farmer.post("/api/soil/lookup", json={"ref_code": ref, "phone_last4": "0011"}).json()
    assert look["status"] == "results_ready" and look["results"]["ec"] == 2.6 and look["ece"] == 5.72
    assert [h["event"] for h in look["history"]] == ["requested", "visit_scheduled", "sample_collected", "results_ready"]


def test_card_upload_checks_file_type():
    c = TestClient(app)
    r = c.post("/api/soil/read-card", files={"card": ("x.gif", b"GIF89a" + b"0" * 3000, "image/gif")})
    assert r.status_code == 415


def test_values_are_range_checked():
    v = soil.clean_values({"ec": "4.2", "ph": 14, "n": -3, "k": 410, "ec_method": "paste", "village": " Pedana "})
    assert v == {"ec": 4.2, "k": 410.0, "ec_method": "paste", "village": "Pedana"}
    assert soil.ece_from({"ec": 2.0}) == 4.4 and soil.ece_from(v) == 4.2
