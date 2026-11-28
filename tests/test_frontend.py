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
    assert len(m["districts"]) == 19 and len(m["crops"]) == 9 and m["season_now"] in ("kharif", "rabi")
    assert all(d["salinity"]["ece"] > 0 for d in m["districts"])


def test_tile_proxy_only_serves_india():
    c = TestClient(app)
    assert c.get("/tiles/sat/5/0/0.jpg").status_code == 404      # Pacific, outside India
    assert c.get("/tiles/sat/20/1/1.jpg").status_code == 404     # zoom too deep
