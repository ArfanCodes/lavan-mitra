from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app


def _login(client):
    res = client.post("/api/auth/login", json={"username": "admin", "password": "AdminPass1234"})
    assert res.status_code == 200
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_market_never_fabricates_missing_prices():
    client = TestClient(app)
    res = client.get("/api/market/overview?commodity_id=rice&market_id=no-such-market")
    assert res.status_code == 200
    assert res.json()["status"] == "unavailable"
    fc = client.get("/api/market/forecast?commodity_id=rice&market_id=no-such-market&horizon_days=30").json()
    assert fc["status"] == "insufficient_data"


def test_market_ingest_forecast_and_storage_calculation():
    client = TestClient(app)
    headers = _login(client)
    blocked = TestClient(app).post("/api/market/admin/sources", json={"name": "Test source"})
    assert blocked.status_code == 401
    source = client.post("/api/market/admin/sources", json={"name": "Test source", "base_url": "https://example.invalid"}, headers=headers)
    assert source.status_code == 200
    sid = source.json()["id"]
    start = date.today() - timedelta(days=35)
    for i in range(35):
        payload = {"source_id": sid, "source_record_id": f"rice-{i}", "commodity_id": "rice", "market_id": "test-mandi",
                   "currency": "INR", "unit": "INR/quintal", "price_type": "modal", "modal_price": 2000 + i * 3,
                   "observation_date": (start + timedelta(days=i)).isoformat(), "publication_date": (start + timedelta(days=i)).isoformat()}
        assert client.post("/api/market/admin/prices", json=payload, headers=headers).status_code == 200
    overview = client.get("/api/market/overview?commodity_id=rice&market_id=test-mandi").json()
    assert overview["status"] == "available" and overview["latest"]["modal_price"] == 2102
    forecast = client.get("/api/market/forecast?commodity_id=rice&market_id=test-mandi&horizon_days=7").json()
    assert forecast["status"] == "available"
    assert forecast["backtest"]["method"] == "chronological holdout"
    storage = client.post("/api/market/storage", json={"quantity_q": 10, "current_price": 2000, "future_price": 2200, "storage_days": 30,
                                                         "storage_per_q_day": 1, "finance_pct": 12, "expected_loss_pct": 1, "selling_cost": 100})
    assert storage.status_code == 200
    assert storage.json()["sell_now_net"] == 19900
