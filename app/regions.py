"""Regional overview (India, state, district) and government scheme targeting.

Scheme suggestions are rules applied to our own data, with the reason shown. They point departments to where a
programme may be relevant; eligibility and current guidelines must be checked with the state department."""
from __future__ import annotations

import json
from functools import lru_cache

from app.config import DATA_DIR
from app.engine import EngineError, LandInput, PRESET_WEIGHTS, evaluate, load_data

SCHEMES = {
    "soil_health": {"name": "Soil Health and Fertility (soil testing, under PM-RKVY)", "url": "https://soilhealth.dac.gov.in/",
                    "what": "Soil testing and Soil Health Cards"},
    "seed": {"name": "Seed support for salt-tolerant varieties (National Food Security and Nutrition Mission and state seed programmes)",
             "url": "https://www.nfsm.gov.in/", "what": "Seed distribution and demonstrations"},
    "pmksy": {"name": "PMKSY Per Drop More Crop (micro-irrigation, under PM-RKVY)", "url": "https://pmksy.gov.in/",
              "what": "Drip and sprinkler irrigation, water harvesting"},
    "pmfby": {"name": "Pradhan Mantri Fasal Bima Yojana (crop insurance)", "url": "https://pmfby.gov.in/",
              "what": "Insurance against crop loss"},
    "nmeo": {"name": "National Mission on Edible Oils, Oilseeds (mustard)", "url": "https://nmeo.dac.gov.in/",
             "what": "Oilseed seed, demonstrations and procurement support"},
    "pmmsy": {"name": "PM Matsya Sampada Yojana (seaweed rafts, monolines and tubenets)", "url": "https://pmmsy.dof.gov.in/",
              "what": "Support for seaweed and brackish-water aquaculture units"},
    "nrlm": {"name": "DAY-NRLM (self-help group livelihoods)", "url": "https://aajeevika.gov.in/",
             "what": "Group enterprises and credit for women's self-help groups"},
}
PRIORITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


@lru_cache(maxsize=1)
def regions() -> dict:
    return json.loads((DATA_DIR / "regions.json").read_text(encoding="utf-8"))


def _underused(land: dict) -> dict:
    total = land["fallow_current"] + land["fallow_other"] + land["culturable_waste"]
    return {"kha": round(total, 1), "share_of_agri_land_pct": round(100 * total / land["agri_land"], 1) if land["agri_land"] else None}


def india_overview() -> dict:
    r = regions()
    states = []
    for s in r["states"]:
        states.append({"code": s["code"], "name": s["name"], "lat": s["lat"], "lon": s["lon"], "salt_kha": s["salt_kha"],
                       "underused": _underused(s["land_kha"]), "net_sown_kha": s["land_kha"]["net_sown"],
                       "salt_share_of_area_pct": round(100 * s["salt_kha"]["total"] / s["land_kha"]["geo"], 1),
                       "covered_districts": len(s["districts"])})
    states.sort(key=lambda x: -x["salt_kha"]["total"])
    return {"salt_kha": r["india"]["salt_kha"], "projected_2050_mha": r["india"]["projected_2050_mha"], "states": states,
            "notes": r["_notes"], "sources": ["state_salt", "asg_landuse", "cssri_total"]}


def state_view(code: str, season: str) -> dict:
    r = regions()
    s = next((x for x in r["states"] if x["code"] == code), None)
    if s is None:
        raise EngineError("Unknown state")
    data = load_data()
    dists = []
    for did in s["districts"]:
        d = data["districts"][did]
        best = _best(did, season)
        dists.append({"id": did, "name": d["name"], "lat": d["lat"], "lon": d["lon"], "salinity": d["salinity"],
                      "best": best, "cause": d["cause"]})
    return {"code": code, "name": s["name"], "lat": s["lat"], "lon": s["lon"], "salt_kha": s["salt_kha"], "land_kha": s["land_kha"],
            "underused": _underused(s["land_kha"]), "districts": dists, "notes": r["_notes"]}


def _best(did: str, season: str) -> dict | None:
    res = evaluate(LandInput(district_id=did, season=season, weights=dict(PRESET_WEIGHTS["planner"])))
    best = next((c for c in res["crops"] if c["in_season"] and c["id"] != "rice" and c["label"] != "NO_DATA"), None)
    if best is None:
        return None
    return {"id": best["id"], "name": best["name"], "label": best["label"], "p50": best["profit_acre"]["p50"]}


def district_view(did: str, season: str) -> dict:
    data = load_data()
    d = data["districts"].get(did)
    if d is None:
        raise EngineError("Unknown district")
    res = evaluate(LandInput(district_id=did, season=season, weights=dict(PRESET_WEIGHTS["planner"])))
    crops = [c for c in res["crops"] if c["in_season"] and c["label"] != "NO_DATA"][:4]
    state = next(x for x in regions()["states"] if x["code"] == d["state_code"])
    sal = d["salinity"]
    severity = "Very high" if sal["ece"] >= 12 else "High" if sal["ece"] >= 8 else "Moderate" if sal["ece"] >= 4 else "Low"
    return {
        "id": did, "name": d["name"], "state": d["state"], "state_code": d["state_code"], "lat": d["lat"], "lon": d["lon"],
        "cause": d["cause"],
        "salinity": {**sal, "severity": severity},
        "water": {"default_source": d["water"]["default_source"], "note": d["water"]["note"],
                  "season_rain_mm": {k: v["rain_mm"] for k, v in d["seasons"].items()}},
        "climate": {"rain_annual_mm": d["climate"]["rain_annual_mm"], "temp_mean_c": d["climate"]["temp_mean_c"],
                    "humidity_pct": d["climate"]["humidity_pct"], "source": "nasa_power"},
        "crops": [{"id": c["id"], "name": c["name"], "label": c["label"], "p50": c["profit_acre"]["p50"],
                   "loss_prob": c["profit_acre"]["loss_prob"], "yield_kept_pct": c["yield_kept_pct"],
                   "protein_people": c["nutrition"]["protein"]} for c in crops],
        "state_salt_kha": state["salt_kha"], "state_underused": _underused(state["land_kha"]),
        "underused_note": "District-level fallow data is not in our sources; the state figure is shown.",
        "schemes": schemes_for(did, season, res),
    }


def schemes_for(did: str, season: str, res: dict | None = None) -> list:
    data = load_data()
    d = data["districts"][did]
    if res is None:
        res = evaluate(LandInput(district_id=did, season=season, weights=dict(PRESET_WEIGHTS["planner"])))
    crops = {c["id"]: c for c in res["crops"]}
    in_season = [c for c in res["crops"] if c["in_season"] and c["label"] != "NO_DATA"]
    top = in_season[:3]
    rice = crops["rice"]
    sal = d["salinity"]
    out = []

    def add(key, priority, reason):
        out.append({"scheme": key, **SCHEMES[key], "priority": priority, "reason": reason})

    if sal["confidence"] == "low" or sal["sd"] / max(sal["ece"], 0.5) >= 0.45:
        add("soil_health", "High" if sal["confidence"] == "low" else "Medium",
            f"Salinity here is only a district estimate ({sal['ece']} ± {sal['sd']} dS/m). Field soil tests would sharpen crop advice.")
    gap_crops = [c for c in top if not c["seed"]["available"] or c["seed"].get("limited")]
    if gap_crops:
        names = ", ".join(c["name"] for c in gap_crops)
        add("seed", "High" if any(not c["seed"]["available"] for c in gap_crops) else "Medium",
            f"Recommended crops have limited seed locally: {names}.")
    dry = [c for c in top if c["water_mode"] == "rainfed" and c["water_ok_pct"] < 85]
    if dry or d["water"]["default_source"] == "borewell":
        why = (f"Rain covers only about {min(c['water_ok_pct'] for c in dry)}% of crop water need in {season}."
               if dry else "Fields depend on borewells, and coastal groundwater is often saline.")
        add("pmksy", "High" if dry else "Medium", why)
    risky = rice["profit_acre"]["loss_prob"]
    if risky is not None and risky >= 0.25:
        add("pmfby", "High" if risky >= 0.5 else "Medium",
            f"Regular rice here makes a loss in about {round(risky * 10)} of 10 seasons; insurance cushions farmers while they switch.")
    mustard = crops.get("mustard")
    if mustard and mustard["in_season"] and mustard["label"] in ("SAFE", "OKAY") and mustard["grown_here"]:
        add("nmeo", "Medium", f"Mustard is a viable {season} option here ({mustard['label'].lower()}).")
    add("pmmsy", "High" if did == "ramnad" else "Medium",
        "Coastal district with brackish water; ICAR-CIBA's seaweed with shrimp model and seaweed rafts or monolines could add income."
        + (" Tamil Nadu already leads in raft-based seaweed projects." if did == "ramnad" else ""))
    thin = [c for c in top if c["profit_acre"]["p50"] is not None and c["profit_acre"]["p50"] < 8000]
    if thin or did == "ramnad":
        add("nrlm", "Medium", "Farm margins are thin here; group enterprises such as seaweed or seed production can add income for women's self-help groups.")
    out.sort(key=lambda x: PRIORITY_ORDER[x["priority"]])
    return out


def scheme_matrix(season: str) -> dict:
    data = load_data()
    rows = []
    for did in data["district_order"]:
        rows.append({"district": did, "name": data["districts"][did]["name"],
                     "schemes": {s["scheme"]: {"priority": s["priority"], "reason": s["reason"]} for s in schemes_for(did, season)}})
    return {"schemes": {k: v["name"] for k, v in SCHEMES.items()}, "rows": rows,
            "note": "Suggestions are based on this portal's data. Check current scheme guidelines and eligibility with the state department."}
