import numpy as np
import pytest

from app.analysis import crop_mix, multi_year, nutrition_view, planner_summary, seed_demand, sensitivity
from app.engine import EngineError, LandInput, _rel_yield, evaluate, public


def by_id(res, cid):
    return next(c for c in res["crops"] if c["id"] == cid)


def test_maas_hoffman_matches_fao_rice():
    # FAO: paddy rice threshold 3.0, slope 12 -> 50% at 7.2 dS/m (FAO 29 table 4 lists 7.2)
    assert _rel_yield(3.0, 12, np.array([3.0]))[0] == pytest.approx(1.0)
    assert _rel_yield(3.0, 12, np.array([7.2]))[0] == pytest.approx(0.496, abs=0.01)
    assert _rel_yield(3.0, 12, np.array([20.0]))[0] == 0.0


def test_same_input_gives_same_answer():
    a = evaluate(LandInput(district_id="krishna"))
    b = evaluate(LandInput(district_id="krishna"))
    assert [c["profit_acre"] for c in a["crops"]] == [c["profit_acre"] for c in b["crops"]]


def test_salt_tolerant_rice_beats_regular_rice_on_salty_land():
    res = evaluate(LandInput(district_id="krishna", soil_ec=8, soil_test_type="ece"))
    assert by_id(res, "csr_rice")["yield_kept_pct"] > by_id(res, "rice")["yield_kept_pct"]
    assert by_id(res, "csr_rice")["profit_acre"]["better_than_now"] >= 7


def test_soil_test_raises_confidence_and_converts_shc():
    est = evaluate(LandInput(district_id="krishna"))
    tested = evaluate(LandInput(district_id="krishna", soil_ec=4, soil_test_type="ece"))
    assert est["salinity"]["confidence"] == "low" and tested["salinity"]["confidence"] == "high"
    shc = evaluate(LandInput(district_id="krishna", soil_ec=4, soil_test_type="ec12"))
    assert shc["salinity"]["ece"] == pytest.approx(8.8)


def test_saline_irrigation_water_raises_soil_salinity():
    res = evaluate(LandInput(district_id="kachchh", water_source="borewell", water_ec=8))
    assert res["salinity"]["ece"] == pytest.approx(12.0)


def test_no_price_means_no_data_not_a_guess():
    s = by_id(evaluate(LandInput(district_id="kachchh")), "salicornia")
    assert s["label"] == "NO_DATA" and s["profit_acre"]["p50"] is None


def test_seed_gap_blocks_safe_label_in_sundarbans():
    c = by_id(evaluate(LandInput(district_id="s24pgs")), "csr_rice")
    assert c["seed"]["available"] is False and c["label"] != "SAFE"


def test_not_grown_locally_is_never_safe():
    res = evaluate(LandInput(district_id="krishna", season="rabi"))
    assert by_id(res, "wheat")["label"] != "SAFE"


def test_what_if_salt_increase_lowers_profit():
    base = by_id(evaluate(LandInput(district_id="krishna")), "rice")["profit_acre"]["p50"]
    salty = by_id(evaluate(LandInput(district_id="krishna", salt_change=3)), "rice")["profit_acre"]["p50"]
    assert salty < base


def test_bad_inputs_rejected():
    with pytest.raises(EngineError):
        evaluate(LandInput(district_id="nowhere"))
    with pytest.raises(EngineError):
        evaluate(LandInput(district_id="krishna", season="summer"))
    with pytest.raises(EngineError):
        crop_mix(LandInput(district_id="krishna"), "csr_rice", "jowar", 1.5)


def test_mix_and_plans_and_views():
    m = crop_mix(LandInput(district_id="krishna"), "csr_rice", "jowar", 0.6)
    assert m["mix"]["loss_prob"] <= max(m["only_a"]["loss_prob"], m["only_b"]["loss_prob"])
    plans = multi_year(LandInput(district_id="krishna"), 3)
    assert plans and all(p["years"] == 3 for p in plans)
    assert len(planner_summary("kharif")) == 19
    assert nutrition_view("krishna")[0]["protein_people"] >= 0
    assert seed_demand("csr_rice", 1000)["seed_tonnes"] == 50.0
    assert sensitivity(LandInput(district_id="krishna"), "csr_rice")


def test_public_result_has_no_raw_arrays():
    assert "_profits" not in public(evaluate(LandInput(district_id="krishna")))
