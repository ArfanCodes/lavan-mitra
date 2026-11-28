from fastapi.testclient import TestClient

from app.main import app


def test_portal_and_assets_served():
    c = TestClient(app)
    r = c.get("/")
    assert r.status_code == 200 and "Lavan Mitra" in r.text and "script-src 'self'" in r.headers["content-security-policy"]
    for path in ("/static/js/app.js", "/static/css/app.css", "/static/vendor/leaflet/leaflet.js", "/static/img/logo.svg"):
        assert c.get(path).status_code == 200, path
    assert "<script>" not in r.text  # no inline scripts, so the strict CSP holds


def test_meta_has_everything_the_portal_needs():
    m = TestClient(app).get("/api/meta").json()
    assert len(m["districts"]) == 5 and len(m["crops"]) == 9 and m["season_now"] in ("kharif", "rabi")
    assert all(d["salinity"]["ece"] > 0 for d in m["districts"])
