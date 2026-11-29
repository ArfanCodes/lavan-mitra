"""Public endpoints for farmers (no login). Rate-limited; never return other people's data."""
from __future__ import annotations

import hmac
import json
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request

from app import db, security
from app.analysis import explain
from app.engine import EngineError, LandInput, evaluate, load_data, public as public_result
from app.schemas import FeedbackRequest, LandRequest, LookupRequest, QuestionRequest, StrategyRequest, SupportRequest
from app.support import match as support_match
from app.strategy import plans

router = APIRouter(prefix="/api")
REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LANGS = {"te": "తెలుగు", "ta": "தமிழ்", "bn": "বাংলা", "gu": "ગુજરાતી", "hi": "हिन्दी", "mr": "मराठी", "kn": "ಕನ್ನಡ", "ml": "മലയാളം", "pa": "ਪੰਜਾਬੀ", "od": "ଓଡ଼ିଆ", "en": "English"}


@router.get("/meta")
def meta():
    data = load_data()
    return {
        "districts": [{"id": d["id"], "name": d["name"], "local_name": d["local_name"], "state": d["state"], "state_code": d["state_code"],
                       "language": d["language"], "lat": d["lat"], "lon": d["lon"], "cause": d["cause"],
                       "salinity": d["salinity"], "water_default": d["water"]["default_source"],
                       "seasons": {k: {"rain_mm": v["rain_mm"], "months": v["months"]} for k, v in d["seasons"].items()}}
                      for d in (data["districts"][i] for i in data["district_order"])],
        "crops": [{"id": c["id"], "name": c["name"], "group": c["group"], "seasons": c["seasons"]}
                  for c in (data["crops"][i] for i in data["crop_order"])],
        "languages": LANGS,
        "sources": data["sources"],
        "season_now": _season_now(),
    }


def _season_now() -> str:
    m = time.localtime().tm_mon
    return "rabi" if m in (10, 11, 12, 1, 2) else "kharif"


@router.post("/advice", dependencies=[Depends(security.rate_limit("advice", 60, 60)), Depends(security.same_origin)])
def advice(req: LandRequest):
    try:
        res = evaluate(LandInput(district_id=req.district_id, current_crop=req.current_crop, season=req.season,
                                 soil_ec=req.soil_ec, soil_test_type=req.soil_test_type, salt_signs=req.salt_signs, brackish=req.brackish,
                                 water_source=req.water_source, water_ec=req.water_ec))
    except EngineError as e:
        raise HTTPException(status_code=400, detail=str(e))
    out = public_result(res)
    for c in out["crops"]:
        c["explain"] = explain(c, out["salinity"])
    return out


@router.post("/advice/plans", dependencies=[Depends(security.rate_limit("plans", 30, 60)), Depends(security.same_origin)])
def advice_plans(req: StrategyRequest):
    try:
        return plans(LandInput(district_id=req.district_id, current_crop=req.current_crop, season=req.season,
                               soil_ec=req.soil_ec, soil_test_type=req.soil_test_type, salt_signs=req.salt_signs, brackish=req.brackish,
                               water_source=req.water_source, water_ec=req.water_ec), req.strategy, req.rotation)
    except EngineError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/support/match", dependencies=[Depends(security.rate_limit("support", 30, 60)), Depends(security.same_origin)])
def support(req: SupportRequest):
    return support_match(req.district_id, req.profile.model_dump())


@router.get("/advisories")
def advisories(district_id: str):
    if district_id not in load_data()["districts"]:
        raise HTTPException(status_code=400, detail="Unknown district")
    rows = db.query("SELECT id, title, body, created_at FROM advisories WHERE district_id = ? AND active = 1 AND expires_at > ? "
                    "ORDER BY created_at DESC LIMIT 20", (district_id, time.time()))
    return [dict(r) for r in rows]


def _new_ref() -> str:
    while True:
        ref = "SS-" + "".join(secrets.choice(REF_ALPHABET) for _ in range(6))
        if db.query_one("SELECT 1 FROM questions WHERE ref_code = ?", (ref,)) is None:
            return ref


@router.post("/questions", dependencies=[Depends(security.rate_limit("ask", 5, 600)), Depends(security.same_origin)])
def ask_officer(req: QuestionRequest, request: Request):
    phone_hash = security.keyed_hash(req.phone)
    recent = db.query_one("SELECT COUNT(*) AS n FROM questions WHERE phone_hash = ? AND created_at > ?",
                          (phone_hash, time.time() - 86400))
    if recent["n"] >= 5:
        raise HTTPException(status_code=429, detail="This number has asked 5 questions today. An officer will reply soon.")
    ref = _new_ref()
    now = time.time()
    ctx = json.dumps({"crop": req.context_crop, "season": req.context_season})
    db.execute("INSERT INTO questions (ref_code, district_id, phone_enc, phone_hash, phone_last2, language, question_text, "
               "from_voice, context_json, status, consent, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (ref, req.district_id, security.encrypt(req.phone), phone_hash, req.phone[-2:], req.language,
                req.question, int(req.from_voice), ctx, "open", 1, now, now))
    security.audit(None, "question.create", ref, request)
    return {"ref_code": ref}


@router.post("/questions/lookup", dependencies=[Depends(security.rate_limit("lookup", 10, 60)), Depends(security.same_origin)])
def lookup(req: LookupRequest, request: Request):
    if not security.limiter.check(f"lookup-ref:{req.ref_code}", 8, 900):
        raise HTTPException(status_code=429, detail="Too many tries for this reference. Try again in 15 minutes.")
    row = db.query_one("SELECT id, phone_enc, question_text, status, created_at, district_id, language FROM questions WHERE ref_code = ?",
                       (req.ref_code,))
    phone = security.decrypt(row["phone_enc"]) if row else ""
    if row is None or not hmac.compare_digest(phone[-4:], req.phone_last4):
        raise HTTPException(status_code=404, detail="No question found with that reference and number.")
    replies = db.query("SELECT r.reply_text, r.created_at, u.display_name FROM replies r JOIN users u ON u.id = r.officer_id "
                       "WHERE r.question_id = ? ORDER BY r.created_at", (row["id"],))
    return {"ref_code": req.ref_code, "question": row["question_text"], "status": row["status"], "asked_at": row["created_at"],
            "language": row["language"], "replies": [dict(r) for r in replies]}


@router.post("/feedback", dependencies=[Depends(security.rate_limit("feedback", 5, 600)), Depends(security.same_origin)])
def farmer_feedback(req: FeedbackRequest, request: Request):
    predicted = None
    try:
        res = evaluate(LandInput(district_id=req.district_id, season=req.season, current_crop="rice"))
        c = next(x for x in res["crops"] if x["id"] == req.crop_id)
        predicted = round(c["harvest_kg_acre"] / 100, 1)
    except (EngineError, StopIteration):
        pass
    fid = db.execute("INSERT INTO feedback (district_id, ref_code, crop_id, season, year, yield_q_acre, predicted_q_acre, problems, note, status, created_at) "
                     "VALUES (?,?,?,?,?,?,?,?,?, 'reported', ?)",
                     (req.district_id, req.ref_code, req.crop_id, req.season, req.year, req.yield_q_acre, predicted,
                      ",".join(req.problems), req.note, time.time()))
    security.audit(None, "feedback.create", str(fid), request)
    return {"ok": True, "predicted_q_acre": predicted}
