"""Soil Health Card reading, official soil test requests, and the officer's field visit and lab result workflow.

Farmers: read a card photo, request a soil test (reference ST-XXXXXX), and look up the stage and results with the
reference and the last 4 digits of their mobile. Officers (own district only): see requests, move them through
visit scheduled -> sample collected -> results sent, and enter results by typing, speaking or uploading the card.
The results then appear under the farmer's reference."""
from __future__ import annotations

import hmac
import json
import secrets
import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from app import db, security, soil
from app.schemas import LookupRequest, SoilRequest, SoilResults, SoilStage, SpokenValues

router = APIRouter(prefix="/api")
REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CARD_TYPES = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "application/pdf": "pdf"}
MAX_CARD = 8_000_000
STAGES = ("requested", "visit_scheduled", "sample_collected", "results_ready", "closed")


async def _read_upload(card: UploadFile) -> tuple[bytes, str, str]:
    ctype = (card.content_type or "").split(";")[0].strip().lower()
    if ctype not in CARD_TYPES:
        raise HTTPException(status_code=415, detail="Send a photo (JPG or PNG) or a PDF of the card.")
    data = await card.read(MAX_CARD + 1)
    if len(data) > MAX_CARD:
        raise HTTPException(status_code=413, detail="The file is too large. Send a photo under 8 MB.")
    if len(data) < 2000:
        raise HTTPException(status_code=400, detail="The file looks empty.")
    return data, "card." + CARD_TYPES[ctype], ctype


def _read_card_values(data: bytes, name: str, ctype: str, language: str) -> dict:
    text = soil.card_text(data, name, ctype, language)
    values = soil.values_from_text(text) if text else {}
    if "ec" not in values and "ph" not in values:
        raise HTTPException(status_code=422, detail="We could not find soil test values on this card. Take a clear photo of the results table.")
    return {"values": values, "ece": soil.ece_from(values)}


@router.post("/soil/read-card", dependencies=[Depends(security.rate_limit("card", 6, 600)), Depends(security.same_origin)])
async def read_card(card: UploadFile = File(...), language: str = Form("en")):
    """Farmer uploads a Soil Health Card. The image is read and discarded; only the numbers come back."""
    data, name, ctype = await _read_upload(card)
    return _read_card_values(data, name, ctype, language)


def _new_ref() -> str:
    while True:
        ref = "ST-" + "".join(secrets.choice(REF_ALPHABET) for _ in range(6))
        if db.query_one("SELECT 1 FROM soil_tests WHERE ref_code = ?", (ref,)) is None:
            return ref


def _history_add(row, event: str, user_id=None) -> str:
    h = json.loads(row["history_json"] or "[]") if row is not None else []
    h.append({"event": event, "at": time.time(), "by": user_id})
    return json.dumps(h)


@router.post("/soil/request", dependencies=[Depends(security.rate_limit("soilreq", 3, 600)), Depends(security.same_origin)])
def request_soil_test(req: SoilRequest, request: Request):
    if not req.consent:
        raise HTTPException(status_code=400, detail="Please agree so the officer can call you.")
    phone_hash = security.keyed_hash(req.phone)
    open_n = db.query_one("SELECT COUNT(*) AS n FROM soil_tests WHERE phone_hash = ? AND status NOT IN ('results_ready','closed')", (phone_hash,))
    if open_n["n"] >= 2:
        raise HTTPException(status_code=429, detail="This number already has soil test requests waiting. The officer will call you.")
    ref = _new_ref()
    now = time.time()
    db.execute("INSERT INTO soil_tests (ref_code, district_id, phone_enc, phone_hash, phone_last2, language, village, crop, season, salt_signs, "
               "status, history_json, consent, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?, 'requested', ?, 1, ?, ?)",
               (ref, req.district_id, security.encrypt(req.phone), phone_hash, req.phone[-2:], req.language, req.village, req.crop,
                req.season, req.salt_signs, _history_add(None, "requested"), now, now))
    security.audit(None, "soil.request", ref, request)
    return {"ref_code": ref}


def _public_row(row) -> dict:
    return {"ref_code": row["ref_code"], "district_id": row["district_id"], "status": row["status"], "visit_date": row["visit_date"],
            "village": row["village"], "crop": row["crop"], "season": row["season"],
            "results": json.loads(row["results_json"]) if row["results_json"] else None, "result_source": row["result_source"],
            "officer_note": row["officer_note"], "history": json.loads(row["history_json"] or "[]"),
            "created_at": row["created_at"], "updated_at": row["updated_at"]}


@router.post("/soil/lookup", dependencies=[Depends(security.rate_limit("lookup", 10, 60)), Depends(security.same_origin)])
def lookup_soil(req: LookupRequest):
    if not security.limiter.check(f"lookup-ref:{req.ref_code}", 8, 900):
        raise HTTPException(status_code=429, detail="Too many tries for this reference. Try again in 15 minutes.")
    row = db.query_one("SELECT * FROM soil_tests WHERE ref_code = ?", (req.ref_code,))
    phone = security.decrypt(row["phone_enc"]) if row else ""
    if row is None or not hmac.compare_digest(phone[-4:], req.phone_last4):
        raise HTTPException(status_code=404, detail="No soil test found with that reference and number.")
    out = _public_row(row)
    out["ece"] = soil.ece_from(out["results"] or {})
    return out


# ------------------------------------------------------------------ officer side
OFFICER = ("officer", "admin")


def _soil_or_404(sid: int, user: dict):
    row = db.query_one("SELECT * FROM soil_tests WHERE id = ?", (sid,))
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    security.district_scope(user, row["district_id"])
    return row


@router.get("/officer/soil")
def officer_soil(status: str = "active", user: dict = Depends(security.require_roles(*OFFICER))):
    where, params = " WHERE 1=1", []
    if user["role"] == "officer":
        where += " AND district_id = ?"
        params.append(user["district_id"])
    counts = {s: 0 for s in STAGES}
    for r in db.query("SELECT status, COUNT(*) AS n FROM soil_tests" + where + " GROUP BY status", tuple(params)):
        counts[r["status"]] = r["n"]
    sql = "SELECT * FROM soil_tests" + where
    if status == "active":
        sql += " AND status IN ('requested','visit_scheduled','sample_collected')"
    elif status in STAGES:
        sql += " AND status = ?"
        params.append(status)
    elif status != "all":
        raise HTTPException(status_code=400, detail="Bad status")
    rows = db.query(sql + " ORDER BY updated_at DESC LIMIT 200", tuple(params))
    items = []
    for r in rows:
        d = _public_row(r)
        d["id"] = r["id"]
        d["language"] = r["language"]
        d["salt_signs"] = r["salt_signs"]
        d["phone_masked"] = security.mask_phone(r["phone_last2"])
        items.append(d)
    return {"counts": counts, "items": items}


@router.post("/officer/soil/{sid}/phone")
def soil_phone(sid: int, request: Request, user: dict = Depends(security.require_roles("officer"))):
    row = _soil_or_404(sid, user)
    security.audit(user["id"], "phone.view", row["ref_code"], request)
    return {"phone": security.decrypt(row["phone_enc"])}


@router.post("/officer/soil/{sid}/stage")
def soil_stage(sid: int, req: SoilStage, request: Request, user: dict = Depends(security.require_roles("officer"))):
    row = _soil_or_404(sid, user)
    if req.status == "visit_scheduled" and not req.visit_date:
        raise HTTPException(status_code=400, detail="Pick the visit date.")
    visit = req.visit_date or row["visit_date"]
    db.execute("UPDATE soil_tests SET status = ?, visit_date = ?, officer_id = ?, history_json = ?, updated_at = ? WHERE id = ?",
               (req.status, visit, user["id"], _history_add(row, req.status, user["id"]), time.time(), sid))
    security.audit(user["id"], "soil." + req.status, row["ref_code"], request)
    return {"ok": True}


@router.post("/officer/soil/{sid}/results")
def soil_results(sid: int, req: SoilResults, request: Request, user: dict = Depends(security.require_roles("officer"))):
    row = _soil_or_404(sid, user)
    values = soil.clean_values(req.values)
    if "ec" not in values:
        raise HTTPException(status_code=400, detail="Enter at least the soil EC value.")
    db.execute("UPDATE soil_tests SET status = 'results_ready', results_json = ?, result_source = ?, officer_note = ?, officer_id = ?, "
               "history_json = ?, updated_at = ? WHERE id = ?",
               (json.dumps(values), req.source, req.note, user["id"], _history_add(row, "results_ready", user["id"]), time.time(), sid))
    security.audit(user["id"], "soil.results", row["ref_code"], request)
    return {"ok": True, "values": values}


@router.post("/officer/soil/read-card", dependencies=[Depends(security.rate_limit("card-officer", 20, 600))])
async def officer_read_card(card: UploadFile = File(...), language: str = Form("en"), user: dict = Depends(security.require_roles("officer"))):
    data, name, ctype = await _read_upload(card)
    return _read_card_values(data, name, ctype, language)


@router.post("/officer/soil/spoken", dependencies=[Depends(security.rate_limit("spoken", 30, 600))])
def officer_spoken(req: SpokenValues, user: dict = Depends(security.require_roles("officer"))):
    """Officer speaks the lab results; returns the numbers found in what was said."""
    return {"values": soil.values_from_text(req.transcript)}
