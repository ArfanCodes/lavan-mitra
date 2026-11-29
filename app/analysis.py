"""Explanations, sensitivity, crop mix, multi-year plans and summary views built on the engine."""
from __future__ import annotations

import dataclasses

import numpy as np

from app.engine import (HA_PER_ACRE, PRESET_WEIGHTS, EngineError, LandInput, _r, evaluate, load_data)


def explain(item: dict, salinity: dict) -> list:
    """Factor bars for one crop: how each check pushed it up (+) or down (-), on a -100..100 scale."""
    bars = []
    kept = item["yield_kept_pct"]
    bars.append({"factor": "Soil salinity", "impact": round(kept - 100) if kept < 100 else 20,
                 "text": f"Keeps {kept}% of normal yield at about {salinity['ece']:.1f} dS/m."})
    w = item["water_ok_pct"]
    bars.append({"factor": "Water", "impact": 15 if w >= 95 else round(w - 100),
                 "text": "Irrigated" if item["water_mode"] == "irrigated" else f"Rain covers about {w}% of its need."})
    bars.append({"factor": "Climate and local fit", "impact": 15 if item["grown_here"] else -15,
                 "text": "Grown widely in this state" if item["grown_here"] else "Rarely grown in this state"})
    b = item["buyer"]["strength"]
    bars.append({"factor": "Market demand", "impact": round((b - 0.6) * 100), "text": item["buyer"]["label"]})
    p = item["profit_acre"]
    if p["p50"] is None:
        bars.append({"factor": "Economic return", "impact": -40, "text": "No public price data"})
        bars.append({"factor": "Risk", "impact": -40, "text": "Cannot be worked out"})
    else:
        bars.append({"factor": "Economic return", "impact": round(p["p50"] / 250),
                     "text": f"Typical profit about Rs {p['p50']:,} per acre."})
        bars.append({"factor": "Risk", "impact": round(20 - p["loss_prob"] * 120),
                     "text": f"Loss in about {round(p['loss_prob'] * 10)} of 10 seasons."})
    prot = item["nutrition"]["protein"]
    bars.append({"factor": "Nutrition", "impact": min(60, round(prot * 6)) if prot else -10,
                 "text": f"Protein for about {prot:.0f} people a year per acre" if prot else "Not a food crop, or eaten as oil"})
    for bar in bars:
        bar["impact"] = max(-100, min(100, bar["impact"]))
    return bars


def _p50(res: dict, crop_id: str):
    for c in res["crops"]:
        if c["id"] == crop_id:
            return c["profit_acre"]["p50"]
    return None


def sensitivity(inp: LandInput, crop_id: str) -> list:
    """Which input moves this crop's typical profit the most (tornado chart data)."""
    base = _p50(evaluate(inp), crop_id)
    if base is None:
        return []
    tests = [
        ("Soil salt +2 dS/m", {"salt_change": inp.salt_change + 2}),
        ("Soil salt -2 dS/m", {"salt_change": inp.salt_change - 2}),
        ("Price -15%", {"price_change_pct": inp.price_change_pct - 15}),
        ("Price +15%", {"price_change_pct": inp.price_change_pct + 15}),
        ("Rain -25%", {"rain_change_pct": inp.rain_change_pct - 25}),
        ("Costs +15%", {"cost_change_pct": inp.cost_change_pct + 15}),
    ]
    out = []
    for name, change in tests:
        v = _p50(evaluate(dataclasses.replace(inp, **change)), crop_id)
        out.append({"change": name, "profit_p50": v, "delta": None if v is None else v - base})
    out.sort(key=lambda x: -abs(x["delta"] or 0))
    return out


def _stats(arr: np.ndarray) -> dict:
    return {"p10": _r(np.percentile(arr, 10)), "p50": _r(np.percentile(arr, 50)), "p90": _r(np.percentile(arr, 90)),
            "loss_prob": round(float(np.mean(arr < 0)), 3)}


def crop_mix(inp: LandInput, crop_a: str, crop_b: str, share_a: float) -> dict:
    """Split the land between two crops; the same simulated seasons are used for a fair comparison."""
    if not 0 <= share_a <= 1:
        raise EngineError("Share must be between 0 and 1")
    res = evaluate(inp)
    pa, pb = res["_profits"].get(crop_a), res["_profits"].get(crop_b)
    if pa is None or pb is None:
        raise EngineError("Both crops need price data to test a mix")
    mix = share_a * pa + (1 - share_a) * pb
    return {"a": crop_a, "b": crop_b, "share_a": share_a, "only_a": _stats(pa), "only_b": _stats(pb), "mix": _stats(mix)}


def multi_year(inp: LandInput, years: int = 3) -> list:
    """Compare kharif + rabi crop sequences over 1 to 3 years on total profit, risk and nutrition.
    Soil salinity is held at today's level; the app says so, because year-to-year salt change is not modelled."""
    years = max(1, min(3, int(years)))
    kh = evaluate(dataclasses.replace(inp, season="kharif"))
    rb = evaluate(dataclasses.replace(inp, season="rabi", seed=inp.seed + 1))

    def usable(res):
        return {c["id"]: c for c in res["crops"] if c["in_season"] and c["grown_here"] and c["profit_acre"]["p50"] is not None}

    k_ok, r_ok = usable(kh), usable(rb)
    plans = []
    for k_id, k in k_ok.items():
        for r_id in [None] + list(r_ok):
            pk = kh["_profits"][k_id]
            season_total = pk
            prot = k["nutrition"]["protein"]
            labels = [k["label"]]
            if r_id:
                season_total = pk + rb["_profits"][r_id]
                prot += r_ok[r_id]["nutrition"]["protein"]
                labels.append(r_ok[r_id]["label"])
            total = season_total * years
            plans.append({
                "kharif": k_id, "kharif_name": k["name"], "rabi": r_id, "rabi_name": r_ok[r_id]["name"] if r_id else None,
                "years": years, "total_p50": _r(np.percentile(total, 50)), "total_p10": _r(np.percentile(total, 10)),
                "loss_year_prob": round(float(np.mean(season_total < 0)), 3),
                "protein_people_per_year": round(prot, 1), "labels": labels,
            })
    plans.sort(key=lambda p: (p["loss_year_prob"] > 0.3, -p["total_p10"]))
    return plans[:8]


def seed_demand(crop_id: str, area_ha: float) -> dict:
    data = load_data()
    crop = data["crops"].get(crop_id)
    if crop is None:
        raise EngineError("Unknown crop")
    if area_ha < 0 or area_ha > 1e7:
        raise EngineError("Area out of range")
    rate = crop["seed"].get("rate_kg_ha")
    return {"crop": crop_id, "area_ha": area_ha, "seed_rate_kg_ha": rate,
            "seed_tonnes": None if rate is None else round(rate * area_ha / 1000, 1), "source": "seed_rates"}


def planner_summary(season: str = "kharif") -> list:
    """Best crop per district with balanced weights, income gain over rice, seed need and soil-test priority."""
    data = load_data()
    rows = []
    for did in data["district_order"]:
        d = data["districts"][did]
        res = evaluate(LandInput(district_id=did, season=season, current_crop="rice", weights=dict(PRESET_WEIGHTS["planner"])))
        best = next((c for c in res["crops"] if c["in_season"] and c["id"] != "rice" and c["label"] != "NO_DATA"), None)
        rice = next(c for c in res["crops"] if c["id"] == "rice")
        gain = None
        if best and best["profit_acre"]["p50"] is not None and rice["profit_acre"]["p50"] is not None:
            gain = best["profit_acre"]["p50"] - rice["profit_acre"]["p50"]
        sal = d["salinity"]
        rows.append({
            "district": did, "name": d["name"], "state": d["state"], "lat": d["lat"], "lon": d["lon"],
            "salinity_ece": sal["ece"], "salinity_sd": sal["sd"], "salinity_confidence": sal["confidence"], "cause": d["cause"],
            "best_crop": best["id"] if best else None, "best_name": best["name"] if best else None,
            "best_label": best["label"] if best else None, "best_p50": best["profit_acre"]["p50"] if best else None,
            "gain_vs_rice_per_acre": gain,
            "income_gain_lakh_per_1000_ha": None if gain is None else round(gain / HA_PER_ACRE * 1000 / 1e5, 1),
            "seed_tonnes_per_1000_ha": seed_demand(best["id"], 1000)["seed_tonnes"] if best else None,
            "soil_test_priority": round(sal["sd"] / max(sal["ece"], 0.5), 2),
        })
    ranked = sorted(rows, key=lambda r: -r["soil_test_priority"])
    for n, r in enumerate(ranked, 1):
        r["soil_test_rank"] = n
    return rows


def nutrition_view(district_id: str, season: str = "kharif") -> list:
    """Nutrients and income per acre, side by side, for nutrition and livelihood programmes."""
    res = evaluate(LandInput(district_id=district_id, season=season, weights=dict(PRESET_WEIGHTS["nutrition"])))
    rows = []
    for c in res["crops"]:
        if not c["in_season"]:
            continue
        n = c["nutrition"]
        rows.append({"id": c["id"], "name": c["name"], "label": c["label"], "group": c["group"],
                     "protein_people": n["protein"], "iron_people": n["iron"], "zinc_people": n["zinc"],
                     "energy_people": n["energy"], "profit_p50": c["profit_acre"]["p50"],
                     "harvest_kg_acre": c["harvest_kg_acre"], "score": c["score"], "grown_here": c["grown_here"]})
    rows.sort(key=lambda r: -r["score"])
    return rows


def blue_green_plan(inp: LandInput) -> dict:
    """Three-year pond + bund transition for high-salinity or brackish coastal plots. Crop figures come from the
    engine at today's salt; the pond (seaweed + shrimp) is described from ICAR-CIBA sources and not costed."""
    kh = evaluate(dataclasses.replace(inp, season="kharif"))
    rb = evaluate(dataclasses.replace(inp, season="rabi", seed=inp.seed + 1))
    ece = kh["salinity"]["ece"]
    applies = inp.brackish or ece >= 8.0
    by_k = {c["id"]: c for c in kh["crops"]}
    by_r = {c["id"]: c for c in rb["crops"]}

    def crop_line(c, season):
        p = c["profit_acre"]
        return {"id": c["id"], "name": c["name"], "season": season, "label": c["label"], "yield_kept_pct": c["yield_kept_pct"],
                "p10": p["p10"], "p50": p["p50"], "p90": p["p90"], "loss_prob": p["loss_prob"]}

    rabi_pick = max((by_r[x] for x in ("mustard", "barley") if x in by_r and by_r[x]["profit_acre"]["p50"] is not None),
                    key=lambda c: c["profit_acre"]["p50"], default=None)
    sali = by_k.get("salicornia")
    csr = by_k.get("csr_rice")
    # Year 3 risk check on the same simulated seasons: salt-tolerant rice alone vs followed by a rabi salt-tolerant crop.
    # (Salicornia has no market price in our sources, so it cannot enter a profit-risk figure.)
    risk = None
    if csr and rabi_pick and kh["_profits"].get("csr_rice") is not None and rb["_profits"].get(rabi_pick["id"]) is not None:
        a = kh["_profits"]["csr_rice"]
        both = a + rb["_profits"][rabi_pick["id"]]
        risk = {"second": rabi_pick["name"], "only_csr_loss": round(float(np.mean(a < 0)), 3), "both_loss": round(float(np.mean(both < 0)), 3),
                "only_csr_p10": _r(np.percentile(a, 10)), "both_p10": _r(np.percentile(both, 10))}
    years = [
        {"year": 1, "title": "Stabilise and earn", "pond": True,
         "crops": [crop_line(sali, "kharif")] if sali else [],
         "text": "Adapt a brackish pond for seaweed + shrimp; grow Salicornia on the salty pond bunds."},
        {"year": 2, "title": "Diversify the bunds", "pond": True,
         "crops": ([crop_line(sali, "kharif")] if sali else []) + ([crop_line(rabi_pick, "rabi")] if rabi_pick else []),
         "text": "Keep the pond cycle; add salt-tolerant " + (rabi_pick["name"].split(" (")[0].lower() if rabi_pick else "mustard or barley") + " on leached outer plots in rabi."},
        {"year": 3, "title": "Full Blue-Green portfolio", "pond": True,
         "crops": ([crop_line(csr, "kharif")] if csr else []) + ([crop_line(rabi_pick, "rabi")] if rabi_pick else []) + ([crop_line(sali, "kharif")] if sali else []),
         "text": "Pond, Salicornia bunds and salt-tolerant rice (CSR 23 / CSR 27) on reclaimed outer fields."},
    ]
    return {"applies": applies, "ece": ece, "brackish": inp.brackish, "years": years, "risk": risk,
            "pond": kh["pond_option"] or pond_option_text(), "salt_note": "Soil salt is held at today's level; reclamation speed is not modelled."}


def pond_option_text() -> dict:
    return {"name": "Seaweed + shrimp pond (IMTA)", "facts": [
        "Seaweed (Gracilaria salicornia) grown in the shrimp pond takes up excess nitrogen from shrimp waste.",
        "ICAR-CIBA trial: about 1.2 tonnes of seaweed from a 0.1 ha lined pond in two cycles, without extra feed.",
        "Shrimp survival over 95% (co-culture trial) to over 98% (2025 field day) in about 110 days."],
        "sources": ["icar_ciba_imta", "enaca_ciba_seaweed"]}


STRESS = {"cyclone": {"salt_change": 2.5}, "price_crash": {"price_change_pct": -25.0}, "weak_monsoon": {"rain_change_pct": -30.0}}


def stress_test(inp: LandInput, preset: str) -> dict:
    """Before and after one shock, on the same simulated seasons: label flips and typical profit change per crop."""
    if preset not in STRESS:
        raise EngineError("Unknown stress test")
    calm = {"salt_change": 0.0, "rain_change_pct": 0.0, "price_change_pct": 0.0, "cost_change_pct": 0.0}
    base = evaluate(dataclasses.replace(inp, **calm))
    hit = evaluate(dataclasses.replace(inp, **{**calm, **STRESS[preset]}))
    after = {c["id"]: c for c in hit["crops"]}
    rows = []
    for c in base["crops"]:
        if not c["in_season"]:
            continue
        a = after[c["id"]]
        rows.append({"id": c["id"], "name": c["name"], "before": c["label"], "after": a["label"],
                     "p50_before": c["profit_acre"]["p50"], "p50_after": a["profit_acre"]["p50"],
                     "kept_before": c["yield_kept_pct"], "kept_after": a["yield_kept_pct"],
                     "flipped": c["label"] != a["label"]})
    order = {"SAFE": 0, "OKAY": 1, "RISKY": 2, "NO_DATA": 3}
    rows.sort(key=lambda r: (not r["flipped"], order[r["after"]]))
    return {"preset": preset, "shock": STRESS[preset], "ece_before": base["salinity"]["ece"], "ece_after": hit["salinity"]["ece"],
            "rows": rows, "cyclone": base["cyclone"]}


def nutrition_compare(district_id: str, season: str = "kharif") -> dict:
    """Yearly nutrient needs met per acre: regular rice alone vs the Blue-Green split (70% salt-tolerant rice +
    30% Salicornia). Uses ICMR-NIN figures already in the engine; missing values stay missing."""
    res = evaluate(LandInput(district_id=district_id, season=season, weights=dict(PRESET_WEIGHTS["nutrition"])))
    by = {c["id"]: c for c in res["crops"]}
    rice, csr, sal = by["rice"]["nutrition"], by["csr_rice"]["nutrition"], by["salicornia"]["nutrition"]

    def mix(k):
        if csr[k] is None:
            return None
        part = sal[k]
        return round(0.7 * csr[k] + 0.3 * part, 1) if part is not None else None

    return {"salt": res["salinity"]["ece"], "rows": [
        {"nutrient": "protein", "rice": rice["protein"], "blue_green": mix("protein")},
        {"nutrient": "iron", "rice": rice["iron"], "blue_green": mix("iron")},
        {"nutrient": "zinc", "rice": rice["zinc"], "blue_green": mix("zinc")}],
        "note": "People whose yearly need is met by one acre's harvest at this salt. Salicornia iron and zinc are not in our sources, so the mix shows no value for them.",
        "bonus": "Seaweed from a brackish pond is a strong iodine source: Indian seaweeds hold about 2.5 to 740 mg iodine per 100 g dry weight (26 kinds above 100 mg).",
        "sources": ["ifct2017", "nin_rda2020", "salicornia_nutr", "seaweed_iodine"]}
