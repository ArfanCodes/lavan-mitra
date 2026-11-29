"""Cropping strategy: one crop, a published crop mix, and an optional Kharif-to-Rabi rotation.

Strategy is what grows inside one season; rotation is the order across seasons. Both reuse the engine's
per-crop results (salt, water, yield model, prices, nutrition). A mix is only offered when a field trial for that
exact pair is listed in data/cropping.json; otherwise the answer says no tested mix exists.
"""
from __future__ import annotations

import json
from dataclasses import replace
from functools import lru_cache
from typing import Optional

import numpy as np

from app.config import DATA_DIR
from app.engine import LandInput, evaluate, load_data


@lru_cache(maxsize=1)
def cropping_data() -> dict:
    return json.loads((DATA_DIR / "cropping.json").read_text(encoding="utf-8"))


def _r(x) -> int:
    return int(round(float(x) / 100.0) * 100)


def _money(arr: Optional[np.ndarray]) -> Optional[dict]:
    if arr is None:
        return None
    loss = float(np.mean(arr < 0))
    return {"p10": _r(np.percentile(arr, 10)), "p50": _r(np.percentile(arr, 50)), "p90": _r(np.percentile(arr, 90)),
            "loss_prob": round(loss, 3), "label": "SAFE" if loss < 0.10 else "OKAY" if loss < 0.30 else "RISKY"}


def _plan(parts: list, res: dict) -> dict:
    """parts: [(crop_id, share)], shares summing to 1. Share-weighted sums of each crop's own result."""
    crops = {c["id"]: c for c in res["crops"]}
    profits = res["_profits"]
    rows, missing_money = [], []
    for cid, share in parts:
        c = crops[cid]
        if profits[cid] is None:
            missing_money.append(cid)
        rows.append({"crop": cid, "share": round(share, 3), "label": c["label"], "yield_kept_pct": c["yield_kept_pct"],
                     "harvest_kg_acre": round(c["harvest_kg_acre"] * share), "freshwater_mm": round(c["freshwater_mm"] * share),
                     "buyer": c["buyer"]["label"], "buyer_strength": c["buyer"]["strength"],
                     "p50_alone": c["profit_acre"]["p50"]})
    money = None if missing_money else _money(sum(share * profits[cid] for cid, share in parts))
    food = {}
    for k in ("protein", "iron", "zinc"):
        vals = [(crops[cid]["nutrition"].get(k), share) for cid, share in parts]
        food[k] = None if any(v is None for v, _ in vals) else round(sum(v * s for v, s in vals), 1)
    oil = cropping_data()["oil"]
    sources = load_data()["sources"]
    oil_blocks = [{"crop": cid, "facts": [{"text": f["text"], "source": f["source"], "url": sources[f["source"]]["url"]} for f in oil[cid]["facts"]],
                   "gap": oil[cid]["gap"]} for cid, _ in parts if cid in oil]
    weak = [cid for cid, _ in parts if crops[cid]["yield_kept_pct"] < 50]
    return {"parts": rows, "money": money, "missing_money": missing_money, "nutrition": food,
            "freshwater_mm": round(sum(r["freshwater_mm"] for r in rows)),
            "harvest_kg_acre": sum(r["harvest_kg_acre"] for r in rows),
            "market": min(r["buyer_strength"] for r in rows),
            "soil_health": None, "oil": oil_blocks, "salt_weak": weak}


def _profit_arr(parts: list, res: dict) -> Optional[np.ndarray]:
    if any(res["_profits"][cid] is None for cid, _ in parts):
        return None
    return sum(share * res["_profits"][cid] for cid, share in parts)


def _single(res: dict) -> Optional[tuple]:
    for c in res["crops"]:
        if c["in_season"] and c["label"] != "NO_DATA":
            return [(c["id"], 1.0)]
    return None


def _mixes(res: dict, inp: LandInput) -> list:
    cfg = cropping_data()
    sources = load_data()["sources"]
    crops = {c["id"]: c for c in res["crops"]}
    out = []
    for m in cfg["mixes"]:
        if m["season"] != inp.season:
            continue
        if m.get("needs") == "strong_salt_or_brackish" and not (inp.brackish or res["salinity"]["ece"] >= 8.0):
            continue
        if any(not crops[cid]["in_season"] for cid, _ in m["parts"]):
            continue
        total = sum(n for _, n in m["parts"])
        parts = [(cid, n / total) for cid, n in m["parts"]]
        plan = _plan(parts, res)
        src = sources[m["source"]]
        out.append({"id": m["id"], "kind": m["kind"], "layout": m["layout"], "ler": m["ler"], "finding": m["finding"],
                    "trial_land": m["trial_land"], "source": {"id": m["source"], "title": src["title"], "url": src["url"], "year": src["year"]},
                    **plan})
    out.sort(key=lambda p: -(p["money"]["p50"] if p["money"] else -1e12))
    return out


def plans(inp: LandInput, strategy: str = "single", rotation: bool = False) -> dict:
    res = evaluate(inp)
    one = _single(res)
    single = _plan(one, res) if one else None
    mixes = _mixes(res, inp)
    sp = single["money"]["p50"] if single and single["money"] else None
    for m in mixes:
        m["vs_single"] = None if (sp is None or m["money"] is None) else m["money"]["p50"] - sp
    out = {"season": inp.season, "salinity": res["salinity"], "strategy": strategy, "single": single,
           "multi": {"available": bool(mixes), "options": mixes,
                     "none_reason": None if mixes else "No field-tested crop mix in our sources fits this season and this land. Growing one crop is the tested choice here."}}
    if rotation:
        other = "rabi" if inp.season == "kharif" else "kharif"
        res2 = evaluate(replace(inp, season=other))
        mixes2 = _mixes(res2, replace(inp, season=other))
        seasons = {}
        arrs = []
        for season, r, mx in ((inp.season, res, mixes), (other, res2, mixes2)):
            pick = None
            usable = [m for m in mx if m["money"] is None or m["money"]["label"] != "RISKY"]
            if strategy == "multi" and usable:
                best = usable[0]
                pick = {"kind": "mix", "id": best["id"], "parts": [(p["crop"], p["share"]) for p in best["parts"]]}
            else:
                s = _single(r)
                pick = {"kind": "single", "parts": s} if s else None
            if pick is None:
                seasons[season] = None
                arrs.append(None)
                continue
            plan = _plan(pick["parts"], r)
            seasons[season] = {"kind": pick["kind"], "mix_id": pick.get("id"), **plan}
            arrs.append(_profit_arr(pick["parts"], r))
        year = None if any(a is None for a in arrs) else _money(arrs[0] + arrs[1])
        order = ["kharif", "rabi"]
        out["rotation"] = {"order": order, "seasons": {k: seasons.get(k) for k in order}, "year_money": year,
                           "freshwater_mm": sum(seasons[k]["freshwater_mm"] for k in order if seasons.get(k)),
                           "note": cropping_data()["rotation_note"]}
    return out
