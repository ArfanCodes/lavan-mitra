"""Signed-in endpoints: officer inbox and tools, analysis desk, planner, nutrition and admin.
Every route checks the role on the server; officers only see farmer data from their own district."""
from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, HTTPException, Request

from app import db, security
from app.strategy import food_strategies
from app.analysis import (blue_green_plan, crop_mix, explain, multi_year, nutrition_compare, nutrition_view, planner_summary,
                          seed_demand, sensitivity, stress_test)
from app.engine import EngineError, LandInput, evaluate, load_data, public as public_result
from app import regions as reg
from app.schemas import (ActiveRequest, AdvisoryRequest, DeskRequest, MixRequest, NewUser, PlanRequest, ReplyRequest,
                         SensitivityRequest, StressRequest, VerifyFeedback, VisitRequest)

router = APIRouter(prefix="/api")
STAFF = ("officer", "planner", "nutrition", "admin")


def _land(req: DeskRequest) -> LandInput:
    return LandInput(district_id=req.district_id, current_crop=req.current_crop, season=req.season, soil_ec=req.soil_ec,
                     soil_test_type=req.soil_test_type, water_source=req.water_source, water_ec=req.water_ec,
                     brackish=req.brackish, weights=req.weights.model_dump(), salt_change=req.salt_change, rain_change_pct=req.rain_change_pct,
                     price_change_pct=req.price_change_pct, cost_change_pct=req.cost_change_pct)


def _engine(fn, *args):
    try:
        return fn(*args)
    except EngineError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ------------------------------------------------------------------ analysis desk (all staff)
@router.post("/desk/evaluate")
def desk_evaluate(req: DeskRequest, user: dict = Depends(security.require_roles(*STAFF))):
    out = public_result(_engine(evaluate, _land(req)))
    for c in out["crops"]:
        c["explain"] = explain(c, out["salinity"])
    return out


@router.post("/desk/sensitivity")
def desk_sensitivity(req: SensitivityRequest, user: dict = Depends(security.require_roles(*STAFF))):
    return _engine(sensitivity, _land(req), req.crop_id)


@router.post("/desk/mix")
def desk_mix(req: MixRequest, user: dict = Depends(security.require_roles(*STAFF))):
    return _engine(crop_mix, _land(req), req.crop_a, req.crop_b, req.share_a)


@router.post("/desk/bluegreen")
def desk_bluegreen(req: DeskRequest, user: dict = Depends(security.require_roles(*STAFF))):
    return _engine(blue_green_plan, _land(req))


@router.post("/desk/stress")
def desk_stress(req: StressRequest, user: dict = Depends(security.require_roles(*STAFF))):
    return _engine(stress_test, _land(req), req.preset)


@router.get("/nutrition/compare")
def nutrition_cmp(district_id: str, season: str = "kharif", user: dict = Depends(security.require_roles("nutrition", "planner", "admin", "officer"))):
    if district_id not in load_data()["districts"]:
        raise HTTPException(status_code=400, detail="Unknown district")
    return _engine(nutrition_compare, district_id, _season(season))


@router.post("/desk/plan")
def desk_plan(req: PlanRequest, user: dict = Depends(security.require_roles(*STAFF))):
    return _engine(multi_year, _land(req), req.years)


# ------------------------------------------------------------------ officer: farmer questions
def _question_or_404(qid: int, user: dict):
    row = db.query_one("SELECT * FROM questions WHERE id = ?", (qid,))
    if row is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    security.district_scope(user, row["district_id"])
    return row


@router.get("/officer/questions")
def officer_questions(status: str = "open", user: dict = Depends(security.require_roles("officer", "admin"))):
    if status not in ("open", "answered", "closed", "all"):
        raise HTTPException(status_code=400, detail="Bad status")
    sql = ("SELECT q.id, q.ref_code, q.district_id, q.phone_last2, q.language, q.question_text, q.from_voice, q.context_json, "
           "q.status, q.created_at, (SELECT COUNT(*) FROM replies r WHERE r.question_id = q.id) AS reply_count FROM questions q WHERE 1=1")
    params: list = []
    if user["role"] == "officer":
        sql += " AND q.district_id = ?"
        params.append(user["district_id"])
    if status != "all":
        sql += " AND q.status = ?"
        params.append(status)
    sql += " ORDER BY q.created_at DESC LIMIT 200"
    rows = db.query(sql, tuple(params))
    out = []
    for r in rows:
        d = dict(r)
        d["phone_masked"] = security.mask_phone(d.pop("phone_last2"))
        d["context"] = json.loads(d.pop("context_json") or "{}")
        out.append(d)
    return out


@router.get("/officer/questions/{qid}")
def officer_question(qid: int, user: dict = Depends(security.require_roles("officer", "admin"))):
    row = _question_or_404(qid, user)
    replies = db.query("SELECT r.reply_text, r.created_at, u.display_name FROM replies r JOIN users u ON u.id = r.officer_id "
                       "WHERE r.question_id = ? ORDER BY r.created_at", (qid,))
    return {"id": row["id"], "ref_code": row["ref_code"], "district_id": row["district_id"], "language": row["language"],
            "question": row["question_text"], "from_voice": bool(row["from_voice"]), "status": row["status"],
            "created_at": row["created_at"], "phone_masked": security.mask_phone(row["phone_last2"]),
            "context": json.loads(row["context_json"] or "{}"), "replies": [dict(r) for r in replies]}


@router.post("/officer/questions/{qid}/phone")
def reveal_phone(qid: int, request: Request, user: dict = Depends(security.require_roles("officer"))):
    """Show the full number so the officer can call back. Every view is recorded in the audit log."""
    row = _question_or_404(qid, user)
    security.audit(user["id"], "phone.view", row["ref_code"], request)
    return {"phone": security.decrypt(row["phone_enc"])}


@router.post("/officer/questions/{qid}/reply")
def reply(qid: int, req: ReplyRequest, request: Request, user: dict = Depends(security.require_roles("officer"))):
    row = _question_or_404(qid, user)
    if row["status"] == "closed":
        raise HTTPException(status_code=400, detail="This question is closed.")
    now = time.time()
    with db.transaction() as conn:
        conn.execute("INSERT INTO replies (question_id, officer_id, reply_text, created_at) VALUES (?,?,?,?)",
                     (qid, user["id"], req.reply, now))
        conn.execute("UPDATE questions SET status = 'answered', updated_at = ? WHERE id = ?", (now, qid))
    security.audit(user["id"], "question.reply", row["ref_code"], request)
    return {"ok": True}


@router.post("/officer/questions/{qid}/close")
def close_question(qid: int, request: Request, user: dict = Depends(security.require_roles("officer"))):
    row = _question_or_404(qid, user)
    db.execute("UPDATE questions SET status = 'closed', updated_at = ? WHERE id = ?", (time.time(), qid))
    security.audit(user["id"], "question.close", row["ref_code"], request)
    return {"ok": True}


# ------------------------------------------------------------------ advisories
@router.get("/officer/advisories")
def my_advisories(user: dict = Depends(security.require_roles("officer", "planner", "admin"))):
    if user["role"] == "officer":
        rows = db.query("SELECT * FROM advisories WHERE district_id = ? ORDER BY created_at DESC LIMIT 100", (user["district_id"],))
    else:
        rows = db.query("SELECT * FROM advisories ORDER BY created_at DESC LIMIT 200")
    return [dict(r) for r in rows]


@router.post("/officer/advisories")
def post_advisory(req: AdvisoryRequest, request: Request, user: dict = Depends(security.require_roles("officer", "planner", "admin"))):
    security.district_scope(user, req.district_id)
    now = time.time()
    aid = db.execute("INSERT INTO advisories (district_id, author_id, title, body, created_at, expires_at, active) VALUES (?,?,?,?,?,?,1)",
                     (req.district_id, user["id"], req.title, req.body, now, now + req.days_valid * 86400))
    security.audit(user["id"], "advisory.create", str(aid), request)
    return {"id": aid}


@router.post("/officer/advisories/{aid}/remove")
def remove_advisory(aid: int, request: Request, user: dict = Depends(security.require_roles("officer", "planner", "admin"))):
    row = db.query_one("SELECT district_id FROM advisories WHERE id = ?", (aid,))
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    security.district_scope(user, row["district_id"])
    db.execute("UPDATE advisories SET active = 0 WHERE id = ?", (aid,))
    security.audit(user["id"], "advisory.remove", str(aid), request)
    return {"ok": True}


# ------------------------------------------------------------------ field visits
@router.get("/officer/visits")
def visits(user: dict = Depends(security.require_roles("officer", "planner", "admin"))):
    if user["role"] == "officer":
        rows = db.query("SELECT * FROM visits WHERE district_id = ? ORDER BY visit_date DESC LIMIT 200", (user["district_id"],))
    else:
        rows = db.query("SELECT * FROM visits ORDER BY visit_date DESC LIMIT 500")
    return [dict(r) for r in rows]


@router.post("/officer/visits")
def add_visit(req: VisitRequest, request: Request, user: dict = Depends(security.require_roles("officer"))):
    vid = db.execute("INSERT INTO visits (officer_id, district_id, village, crop_advised, farmers_count, notes, visit_date, created_at) "
                     "VALUES (?,?,?,?,?,?,?,?)", (user["id"], user["district_id"], req.village, req.crop_advised,
                                                   req.farmers_count, req.notes, req.visit_date, time.time()))
    security.audit(user["id"], "visit.create", str(vid), request)
    return {"id": vid}


# ------------------------------------------------------------------ farmer feedback and ground validation
@router.get("/officer/feedback")
def feedback_list(user: dict = Depends(security.require_roles("officer", "planner", "admin"))):
    if user["role"] == "officer":
        rows = db.query("SELECT * FROM feedback WHERE district_id = ? ORDER BY created_at DESC LIMIT 200", (user["district_id"],))
    else:
        rows = db.query("SELECT * FROM feedback ORDER BY created_at DESC LIMIT 500")
    return [dict(r) for r in rows]


@router.post("/officer/feedback/{fid}/verify")
def verify_feedback(fid: int, req: VerifyFeedback, request: Request, user: dict = Depends(security.require_roles("officer"))):
    row = db.query_one("SELECT district_id FROM feedback WHERE id = ?", (fid,))
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    security.district_scope(user, row["district_id"])
    db.execute("UPDATE feedback SET status = ?, verified_by = ? WHERE id = ?", (req.status, user["id"], fid))
    security.audit(user["id"], f"feedback.{req.status}", str(fid), request)
    return {"ok": True}


# ------------------------------------------------------------------ planner
@router.get("/planner/summary")
def planner(season: str = "kharif", user: dict = Depends(security.require_roles("planner", "admin", "officer", "nutrition"))):
    if season not in ("kharif", "rabi"):
        raise HTTPException(status_code=400, detail="Bad season")
    return planner_summary(season)


@router.get("/planner/validation")
def validation(user: dict = Depends(security.require_roles("planner", "admin"))):
    rows = db.query("SELECT district_id, crop_id, COUNT(*) AS reports, AVG(yield_q_acre) AS actual, AVG(predicted_q_acre) AS predicted "
                    "FROM feedback WHERE status = 'verified' AND yield_q_acre IS NOT NULL GROUP BY district_id, crop_id")
    out = []
    for r in rows:
        d = dict(r)
        if d["predicted"]:
            d["error_pct"] = round(100 * (d["actual"] - d["predicted"]) / d["predicted"], 1)
        out.append(d)
    return out


@router.get("/planner/activity")
def activity(user: dict = Depends(security.require_roles("planner", "admin"))):
    q = {r["district_id"]: dict(r) for r in db.query(
        "SELECT district_id, COUNT(*) AS questions, SUM(status='open') AS open FROM questions GROUP BY district_id")}
    v = {r["district_id"]: dict(r) for r in db.query(
        "SELECT district_id, COUNT(*) AS visits, SUM(farmers_count) AS farmers FROM visits GROUP BY district_id")}
    return [{"district_id": did, **q.get(did, {"questions": 0, "open": 0}), **v.get(did, {"visits": 0, "farmers": 0})}
            for did in load_data()["district_order"]]


@router.get("/planner/seed-demand")
def planner_seed(crop_id: str, area_ha: float, user: dict = Depends(security.require_roles("planner", "admin", "officer"))):
    return _engine(seed_demand, crop_id, area_ha)


# ------------------------------------------------------------------ nutrition programmes
@router.get("/nutrition/view")
def nutrition(district_id: str, season: str = "kharif", user: dict = Depends(security.require_roles("nutrition", "planner", "admin", "officer"))):
    if district_id not in load_data()["districts"] or season not in ("kharif", "rabi"):
        raise HTTPException(status_code=400, detail="Bad district or season")
    return nutrition_view(district_id, season)


# ------------------------------------------------------------------ admin
@router.get("/admin/users")
def list_users(user: dict = Depends(security.require_roles("admin"))):
    rows = db.query("SELECT id, username, display_name, role, district_id, active, created_at FROM users ORDER BY id")
    return [dict(r) for r in rows]


@router.post("/admin/users")
def create_user(req: NewUser, request: Request, user: dict = Depends(security.require_roles("admin"))):
    if req.role == "officer" and not req.district_id:
        raise HTTPException(status_code=400, detail="Officers need a district.")
    if db.query_one("SELECT 1 FROM users WHERE username = ?", (req.username,)):
        raise HTTPException(status_code=400, detail="That username is taken.")
    temp = security.generate_password()
    uid = db.execute("INSERT INTO users (username, display_name, password_hash, role, district_id, active, created_at) VALUES (?,?,?,?,?,1,?)",
                     (req.username, req.display_name, security.hash_password(temp), req.role,
                      req.district_id if req.role == "officer" else None, time.time()))
    security.audit(user["id"], "user.create", req.username, request)
    return {"id": uid, "temporary_password": temp}


@router.post("/admin/users/{uid}/reset-password")
def reset_password(uid: int, request: Request, user: dict = Depends(security.require_roles("admin"))):
    if db.query_one("SELECT 1 FROM users WHERE id = ?", (uid,)) is None:
        raise HTTPException(status_code=404, detail="Not found")
    temp = security.generate_password()
    db.execute("UPDATE users SET password_hash = ?, failed_logins = 0, locked_until = 0 WHERE id = ?", (security.hash_password(temp), uid))
    security.destroy_user_sessions(uid)
    security.audit(user["id"], "user.reset_password", str(uid), request)
    return {"temporary_password": temp}


@router.post("/admin/users/{uid}/active")
def set_active(uid: int, req: ActiveRequest, request: Request, user: dict = Depends(security.require_roles("admin"))):
    if uid == user["id"] and not req.active:
        raise HTTPException(status_code=400, detail="You cannot switch off your own account.")
    db.execute("UPDATE users SET active = ? WHERE id = ?", (int(req.active), uid))
    if not req.active:
        security.destroy_user_sessions(uid)
    security.audit(user["id"], "user.active" if req.active else "user.disable", str(uid), request)
    return {"ok": True}


@router.get("/admin/audit")
def audit_log(user: dict = Depends(security.require_roles("admin"))):
    rows = db.query("SELECT a.id, a.action, a.target, a.ip, a.created_at, u.username FROM audit_log a "
                    "LEFT JOIN users u ON u.id = a.user_id ORDER BY a.id DESC LIMIT 300")
    return [dict(r) for r in rows]


# ------------------------------------------------------------------ regional overview and scheme targeting
def _season(season: str) -> str:
    if season not in ("kharif", "rabi"):
        raise HTTPException(status_code=400, detail="Bad season")
    return season


@router.get("/regions/india")
def region_india(user: dict = Depends(security.require_roles(*STAFF))):
    return reg.india_overview()


@router.get("/regions/state/{code}")
def region_state(code: str, season: str = "kharif", user: dict = Depends(security.require_roles(*STAFF))):
    if len(code) != 2 or not code.isalpha():
        raise HTTPException(status_code=400, detail="Bad state code")
    return _engine(reg.state_view, code.upper(), _season(season))


@router.get("/regions/district/{did}")
def region_district(did: str, season: str = "kharif", user: dict = Depends(security.require_roles(*STAFF))):
    if did not in load_data()["districts"]:
        raise HTTPException(status_code=400, detail="Unknown district")
    out = _engine(reg.district_view, did, _season(season))
    c = _field_counts().get(did, {})
    out["field"] = {"requested": c.get("requested", 0), "visit_scheduled": c.get("visit_scheduled", 0), "sample_collected": c.get("sample_collected", 0),
                    "results_ready": c.get("results_ready", 0), "open_questions": c.get("open_questions", 0)}
    return out


def _field_counts() -> dict:
    """Soil test requests by stage and open farmer questions, per district, from this portal's own records."""
    out: dict = {}
    for r in db.query("SELECT district_id, status, COUNT(*) AS n FROM soil_tests GROUP BY district_id, status"):
        out.setdefault(r["district_id"], {})[r["status"]] = r["n"]
    for r in db.query("SELECT district_id, COUNT(*) AS n FROM questions WHERE status = 'open' GROUP BY district_id"):
        out.setdefault(r["district_id"], {})["open_questions"] = r["n"]
    return out


@router.get("/regions/planning")
def region_planning(season: str = "kharif", user: dict = Depends(security.require_roles(*STAFF))):
    """Field intervention ranking for covered districts. Severity = district salinity estimate (ECe / 12, capped at 1);
    agricultural dependence = state net sown area / geographical area (ASG 2022-23); pending work = open soil-test
    requests and open questions, scaled to the busiest district. Score = 50% severity + 30% dependence + 20% pending work.
    The weights are this portal's choice and are shown on the page."""
    season = _season(season)
    data = load_data()
    states = {st["code"]: st for st in reg.regions()["states"]}
    counts = _field_counts()
    rows = []
    for did in data["district_order"]:
        d = data["districts"][did]
        st = states.get(d["state_code"])
        c = counts.get(did, {})
        pending = c.get("requested", 0) + c.get("visit_scheduled", 0) + c.get("sample_collected", 0)
        rows.append({"id": did, "name": d["name"], "state": d["state"], "state_code": d["state_code"], "lat": d["lat"], "lon": d["lon"],
                     "ece": d["salinity"]["ece"], "confidence": d["salinity"]["confidence"],
                     "dependence": round(st["land_kha"]["net_sown"] / st["land_kha"]["geo"], 3) if st else None,
                     "tests": {"requested": c.get("requested", 0), "visit_scheduled": c.get("visit_scheduled", 0),
                               "sample_collected": c.get("sample_collected", 0), "results_ready": c.get("results_ready", 0)},
                     "pending": pending, "open_questions": c.get("open_questions", 0), "best": reg._best(did, season)})
    top = max([r["pending"] + r["open_questions"] for r in rows] + [1])
    for r in rows:
        sev = min(1.0, r["ece"] / 12.0)
        work = (r["pending"] + r["open_questions"]) / top
        r["parts"] = {"severity": round(sev, 2), "dependence": r["dependence"], "work": round(work, 2)}
        r["score"] = round(100 * (0.5 * sev + 0.3 * (r["dependence"] or 0) + 0.2 * work))
    rows.sort(key=lambda r: -r["score"])
    return {"rows": rows, "weights": {"severity": 0.5, "dependence": 0.3, "work": 0.2}}


@router.get("/regions/schemes")
def region_schemes(season: str = "kharif", user: dict = Depends(security.require_roles(*STAFF))):
    return reg.scheme_matrix(_season(season))


@router.get("/nutrition/strategies")
def nutrition_strategies(district_id: str, season: str = "kharif", food_share: float = 0.5,
                         user: dict = Depends(security.require_roles("nutrition", "planner", "admin", "officer"))):
    if district_id not in load_data()["districts"]:
        raise HTTPException(status_code=400, detail="Unknown district")
    if not 0.1 <= food_share <= 0.9:
        raise HTTPException(status_code=400, detail="food_share must be between 0.1 and 0.9")
    return _engine(food_strategies, district_id, _season(season), food_share)
