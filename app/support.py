"""Farmer Support & Opportunities: verified schemes, NGO work and trainings, matched to what the farmer tells us.

The matcher never says a farmer qualifies. It says "may be eligible" when nothing the farmer told us breaks a
published rule, "not eligible" only when an answer breaks a rule written in the scheme guidelines, and otherwise
lists the missing answers. Final eligibility is decided by the scheme office.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Optional

from app.config import DATA_DIR
from app.engine import load_data

STATUS_ORDER = {"may_be_eligible": 0, "need_info": 1, "not_eligible": 2}
AVAIL_ORDER = {"open": 0, "seasonal": 1, "unknown": 2, "closed": 3}


@lru_cache(maxsize=1)
def support_data() -> dict:
    return json.loads((DATA_DIR / "support.json").read_text(encoding="utf-8"))


def _context(district_id: Optional[str]) -> dict:
    if not district_id:
        return {}
    d = load_data()["districts"].get(district_id)
    if d is None:
        return {}
    sal = d["salinity"]
    return {"state": d["state_code"], "coastal": True,   # every covered district is on the coast (data/districts.json causes)
            "water": d["water"]["default_source"], "salt_conf": sal["confidence"], "ece": sal["ece"]}


def _check(s: dict, p: dict, ctx: dict) -> dict:
    rules = s.get("rules", {})
    missing, blocks, notes, why = [], [], [], []
    land = p.get("land")
    if rules.get("needs_land_owner"):
        if land is None:
            missing.append("land")
        elif land == "none":
            blocks.append("needs land in the family's name")
        elif land == "tenant":
            if s["id"] == "pm_kisan":
                blocks.append("PM-KISAN is for landholding families; tenant farmers are not covered")
            else:
                notes.append("tenant: check the state's lease rule")
    elif rules.get("tenant_ok"):
        if land is None:
            missing.append("land")
        elif land == "none":
            blocks.append("needs land you farm, owned or on tenancy")
    if rules.get("excludes_income_tax"):
        if p.get("income_tax") is None:
            missing.append("income_tax")
        elif p["income_tax"]:
            blocks.append("a family member paid income tax in the last assessment year")
    if rules.get("excludes_govt_employee"):
        if p.get("govt_job") is None:
            missing.append("govt_job")
        elif p["govt_job"]:
            blocks.append("a family member is a government employee or pensioner (see guideline exclusions)")
    if rules.get("coastal_only"):
        if not ctx:
            missing.append("district")
        elif not ctx.get("coastal"):
            blocks.append("only for coastal areas")
    if "small_farmer_acres" in rules:
        if p.get("acres") is None:
            notes.append("55% for small and marginal farmers (up to 2 ha), 45% for others")
        else:
            notes.append("small or marginal farmer: 55% share" if p["acres"] <= rules["small_farmer_acres"] else "above 2 ha: 45% share")
    if rules.get("higher_share_groups"):
        if p.get("group") in rules["higher_share_groups"]:
            notes.append("higher 60% share for SC, ST and women")
        else:
            notes.append("40% share; 60% for SC, ST and women")

    # Why it fits this farm (relevance), from the farm's own data.
    rel = 1
    cat = s["category"]
    if "soil" in cat and (not p.get("soil_tested")) and ctx.get("salt_conf") in ("low", "medium"):
        rel += 2; why.append("your salt level is an estimate; a soil test makes the crop advice exact")
    if "irrigation" in cat and ctx.get("water") in ("borewell", "rainfed"):
        rel += 2; why.append("your district relies on " + ctx["water"] + " water; drip saves water and keeps salt down")
    if "insurance" in cat and ctx.get("ece", 0) >= 4:
        rel += 2; why.append("salty land raises the risk of crop loss")
    if "coastal_livelihood" in cat and (p.get("brackish") or ctx.get("ece", 0) >= 8):
        rel += 2; why.append("brackish water or very salty land suits seaweed farming")
    if "income_support" in cat:
        rel += 1; why.append("direct income support for landholding families")
    if "credit" in cat:
        why.append("low-interest crop loans")

    status = "not_eligible" if blocks else ("need_info" if missing else "may_be_eligible")
    return {"status": status, "missing": sorted(set(missing)), "blocks": blocks, "notes": notes, "why": why, "relevance": rel}


def match(district_id: Optional[str], profile: dict) -> dict:
    data = support_data()
    ctx = _context(district_id)
    schemes = []
    for s in data["schemes"]:
        if s["level"] == "state" and s.get("state") != ctx.get("state"):
            continue
        res = _check(s, profile, ctx)
        schemes.append({**{k: s[k] for k in ("id", "name", "level", "category", "benefit", "eligibility", "documents", "steps",
                                             "availability", "availability_note", "apply_url", "sources", "last_verified")}, "match": res})
    schemes.sort(key=lambda x: (STATUS_ORDER[x["match"]["status"]], -x["match"]["relevance"], AVAIL_ORDER[x["availability"]]))
    state = ctx.get("state")
    local = lambda items: sorted(items, key=lambda x: 0 if (state and state in x.get("states", [])) else 1)
    return {"state": state, "schemes": schemes, "ngo": local(data["ngo"]), "training": local(data["training"]),
            "state_schemes_note": "State schemes are not listed yet: only central schemes that apply in every state.",
            "disclaimer": "This shows schemes you may be eligible for from your answers. Only the scheme office can confirm eligibility."}
