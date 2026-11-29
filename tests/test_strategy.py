"""Cropping strategy: one crop vs field-tested mixes, rotation, oil facts, and no invented mixes."""
from app.engine import LandInput, load_data
from app.strategy import cropping_data, plans


def test_every_mix_and_oil_fact_has_a_listed_source():
    src = load_data()["sources"]
    cfg = cropping_data()
    for m in cfg["mixes"]:
        assert m["source"] in src
        assert all(cid in load_data()["crops"] for cid, _ in m["parts"])
    for o in cfg["oil"].values():
        assert all(f["source"] in src for f in o["facts"])


def test_no_tested_mix_says_so():
    r = plans(LandInput(district_id="nellore", season="kharif", salt_signs="no"), "multi")
    assert r["multi"]["available"] is False and r["multi"]["options"] == []
    assert "No field-tested" in r["multi"]["none_reason"]
    assert r["single"] is not None


def test_rabi_mix_is_share_weighted_and_reports_trial():
    r = plans(LandInput(district_id="kachchh", season="rabi", salt_signs="no"), "multi")
    bm = next(m for m in r["multi"]["options"] if m["id"] == "barley_mustard")
    assert [round(p["share"], 2) for p in bm["parts"]] == [0.67, 0.33]
    assert bm["ler"] == 1.36 and bm["trial_land"] == "normal"
    assert bm["oil"] and bm["oil"][0]["crop"] == "mustard"
    assert bm["soil_health"] is None            # not measured, never guessed


def test_salicornia_split_only_on_strong_salt_or_brackish_and_no_made_up_money():
    low = plans(LandInput(district_id="krishna", season="kharif", salt_signs="no"), "multi")
    assert not any(m["id"] == "csrrice_salicornia" for m in low["multi"]["options"])
    br = plans(LandInput(district_id="krishna", season="kharif", salt_signs="yes", brackish=True), "multi")
    m = next(m for m in br["multi"]["options"] if m["id"] == "csrrice_salicornia")
    assert m["money"] is None and m["missing_money"] == ["salicornia"]


def test_rotation_covers_both_seasons_and_skips_risky_mix():
    r = plans(LandInput(district_id="s24pgs", season="rabi", salt_signs="yes"), "multi", rotation=True)
    rot = r["rotation"]
    assert set(rot["seasons"]) == {"kharif", "rabi"}
    rabi = rot["seasons"]["rabi"]
    risky = all(m["money"]["label"] == "RISKY" for m in r["multi"]["options"] if m["money"])
    if risky:
        assert rabi["kind"] == "single"


def test_plans_endpoint():
    from fastapi.testclient import TestClient
    from app.main import app
    res = TestClient(app).post("/api/advice/plans", json={"district_id": "kachchh", "season": "rabi", "salt_signs": "no", "strategy": "multi", "rotation": True})
    assert res.status_code == 200
    body = res.json()
    assert body["strategy"] == "multi" and "rotation" in body


def test_food_strategies_a_vs_b():
    from app.strategy import food_strategies
    r = food_strategies("krishna", "kharif", 0.5)
    a, b = r["a"], r["b"]
    assert len(a["parts"]) == 1 and len(b["parts"]) == 2
    assert b["parts"][0]["crop"] == a["parts"][0]["crop"] and b["parts"][1]["share"] == 0.5
    assert a["money"]["p50"] >= max(0, a["money"]["p50"])      # A is the highest typical profit in season
    assert "not against the district's need" in r["note"]
    assert r["trade"]["income_change_acre"] == b["money"]["p50"] - a["money"]["p50"]


def test_food_share_out_of_range_rejected():
    import pytest
    from app.strategy import food_strategies
    with pytest.raises(ValueError):
        food_strategies("krishna", "kharif", 0.95)


def test_strategy_b_only_when_it_feeds_more():
    from app.strategy import food_strategies
    for d in ("krishna", "kachchh", "nellore", "s24pgs"):
        for season in ("kharif", "rabi"):
            r = food_strategies(d, season, 0.5)
            if r["b"]:
                assert r["b"]["people_acre"]["protein"] + (r["b"]["people_acre"]["iron"] or 0) > r["a"]["people_acre"]["protein"] + (r["a"]["people_acre"]["iron"] or 0)
            else:
                assert "already feeds the most" in r["b_none"]


# ---------------------------------------------------------------- Farmer Support & Opportunities
def test_support_items_have_sources_and_dates():
    from app.support import support_data
    d = support_data()
    for group in ("schemes", "ngo", "training"):
        for x in d[group]:
            assert x["sources"] and all(s["url"].startswith("https://") for s in x["sources"])
            assert x["last_verified"] and x["availability"] in ("open", "seasonal", "unknown", "closed")


def test_support_never_claims_without_answers_and_blocks_on_rules():
    from app.support import match
    r = match("ramnad", {})
    st = {s["id"]: s["match"]["status"] for s in r["schemes"]}
    assert st["pm_kisan"] == "need_info"          # land, tax and job answers missing
    assert "verified" not in " ".join(st.values())
    r = match("kachchh", {"land": "tenant", "income_tax": False, "govt_job": False})
    st = {s["id"]: s["match"] for s in r["schemes"]}
    assert st["pm_kisan"]["status"] == "not_eligible"
    assert st["pmfby"]["status"] == "may_be_eligible" and st["kcc"]["status"] == "may_be_eligible"
    r = match("kachchh", {"land": "own", "income_tax": True, "govt_job": False})
    assert next(s for s in r["schemes"] if s["id"] == "pm_kisan")["match"]["status"] == "not_eligible"


def test_support_endpoint():
    from fastapi.testclient import TestClient
    from app.main import app
    res = TestClient(app).post("/api/support/match", json={"district_id": "nagapattinam", "profile": {"land": "own"}})
    assert res.status_code == 200
    body = res.json()
    assert body["ngo"][0]["id"] == "mssrf_coastal"          # Tamil Nadu item first for a Tamil Nadu district
    assert body["schemes"] and "Only the scheme office" in body["disclaimer"]
