"""Blue-Green features: zones, freshwater saved, brackish water, pond option, stress test, nutrition comparison."""
from app.analysis import blue_green_plan, nutrition_compare, stress_test
from app.engine import LandInput, evaluate, zone_of


def test_zones_follow_fao_classes():
    assert (zone_of(3.9), zone_of(4.0), zone_of(7.9), zone_of(8.0)) == ("green", "salt_smart", "salt_smart", "blue_green")


def test_freshwater_saved_against_regular_rice():
    r = evaluate(LandInput(district_id="krishna", current_crop="rice", season="kharif"))
    fw = r["freshwater"]
    assert fw["baseline_mm"] == 875                     # (450 + 700) / 2 + 300 mm for puddled paddy
    assert fw["per_crop"]["salicornia"]["freshwater_mm"] == 0
    assert fw["split"]["freshwater_mm"] == round(0.7 * 875)
    assert fw["split"]["saved_pct"] == 30


def test_brackish_water_waters_salicornia_and_warns_others():
    r = evaluate(LandInput(district_id="krishna", current_crop="rice", season="kharif", brackish=True))
    sal = next(c for c in r["crops"] if c["id"] == "salicornia")
    rice = next(c for c in r["crops"] if c["id"] == "rice")
    assert sal["water_mode"] == "brackish" and any("brackish" in x for x in sal["reasons"])
    assert any("1.5 times the water EC" in x for x in rice["cautions"])
    assert r["pond_option"] is not None
    with_ec = evaluate(LandInput(district_id="kachchh", current_crop="cotton", season="kharif", brackish=True, water_ec=8.0))
    assert with_ec["salinity"]["ece"] >= 12.0          # 1.5 x 8 dS/m


def test_pond_only_when_brackish_or_strong_salt():
    calm = evaluate(LandInput(district_id="krishna", current_crop="rice", season="kharif", salt_signs="no"))
    assert calm["pond_option"] is None
    assert blue_green_plan(LandInput(district_id="krishna", current_crop="rice", season="kharif", salt_signs="no"))["applies"] is False


def test_cyclone_surge_raises_salt_and_tags_district():
    st = stress_test(LandInput(district_id="krishna", current_crop="rice", season="kharif"), "cyclone")
    assert st["ece_after"] == st["ece_before"] + 2.5
    assert st["cyclone"]["category"] == "Very highly prone"
    assert any(r["flipped"] for r in st["rows"])
    assert stress_test(LandInput(district_id="ramnad", current_crop="rice", season="kharif"), "price_crash")["cyclone"] is None


def test_nutrition_compare_keeps_missing_values_missing():
    n = nutrition_compare("krishna", "kharif")
    rows = {r["nutrient"]: r for r in n["rows"]}
    assert rows["protein"]["blue_green"] > rows["protein"]["rice"]
    assert rows["iron"]["blue_green"] is None and rows["zinc"]["blue_green"] is None
