"""Farmer-facing market intelligence and its narrowly scoped administration."""
from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, HTTPException, Request

from app import db, market, security
from app.schemas import MarketFinderRequest, MarketPriceIngest, MarketSourceRequest, StorageRequest

router = APIRouter(prefix="/api/market")


@router.get("/overview")
def get_overview(commodity_id: str, market_id: str | None = None):
    return market.overview(commodity_id, market_id)


@router.get("/history")
def history(commodity_id: str, market_id: str | None = None, days: int = 30):
    if days not in (7, 30, 90, 180, 365, 1095):
        raise HTTPException(422, "Choose a supported period.")
    return {"observations": market.prices(commodity_id, market_id, days), "kind": "published source observations"}


@router.get("/forecast")
def get_forecast(commodity_id: str, market_id: str, horizon_days: int = 30):
    if horizon_days not in (7, 30, 90, 180):
        raise HTTPException(422, "Choose 7, 30, 90 or 180 days.")
    return market.forecast(commodity_id, market_id, horizon_days)


@router.get("/risk")
def risk(commodity_id: str, market_id: str):
    return market.crash_risk(commodity_id, market_id)


@router.post("/best-market", dependencies=[Depends(security.rate_limit("market-finder", 30, 60)), Depends(security.same_origin)])
def market_finder(req: MarketFinderRequest):
    return market.best_market(req.commodity_id, req.quantity_q, req.distances_km, req.transport_per_km, req.handling_per_q, req.market_fee_pct)


@router.post("/storage", dependencies=[Depends(security.rate_limit("storage", 30, 60)), Depends(security.same_origin)])
def storage(req: StorageRequest):
    return market.storage_analysis(req.quantity_q, req.current_price, req.future_price, req.storage_days, req.storage_per_q_day, req.finance_pct, req.expected_loss_pct, req.selling_cost)


# The remaining endpoints are market-operation admin only; no government portal
# is introduced and no source credentials are sent to the browser.
@router.get("/admin/sources")
def sources(user: dict = Depends(security.require_roles("admin"))):
    return [dict(r) for r in db.query("SELECT id,name,base_url,status,last_success_at,last_error,created_at,updated_at FROM market_sources ORDER BY name")]


@router.post("/admin/sources")
def add_source(req: MarketSourceRequest, request: Request, user: dict = Depends(security.require_roles("admin"))):
    now = time.time()
    try:
        sid = db.execute("INSERT INTO market_sources (name,base_url,status,created_at,updated_at) VALUES (?,?, 'unconfigured',?,?)", (req.name, req.base_url, now, now))
    except Exception:
        raise HTTPException(400, "A source with that name already exists.")
    security.audit(user["id"], "market.source.create", str(sid), request)
    return {"id": sid}


@router.post("/admin/prices")
def ingest_price(req: MarketPriceIngest, request: Request, user: dict = Depends(security.require_roles("admin"))):
    source = db.query_one("SELECT id FROM market_sources WHERE id=? AND status != 'disabled'", (req.source_id,))
    if not source:
        raise HTTPException(400, "Use an active configured data source.")
    now = time.time()
    try:
        pid = db.execute("INSERT INTO market_prices (source_id,source_record_id,commodity_id,variety,grade,market_id,country_code,currency,unit,price_type,minimum_price,maximum_price,modal_price,arrivals_qty,observation_date,publication_date,verification_status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'verified',?)",
                         (req.source_id, req.source_record_id, req.commodity_id, req.variety, req.grade, req.market_id, req.country_code, req.currency, req.unit, req.price_type, req.minimum_price, req.maximum_price, req.modal_price, req.arrivals_qty, req.observation_date, req.publication_date, now))
    except Exception:
        raise HTTPException(409, "This source record has already been ingested.")
    db.execute("UPDATE market_sources SET status='healthy',last_success_at=?,last_error=NULL,updated_at=? WHERE id=?", (now, now, req.source_id))
    security.audit(user["id"], "market.price.ingest", str(pid), request)
    return {"id": pid}


@router.get("/admin/models")
def models(user: dict = Depends(security.require_roles("admin"))):
    rows = db.query("SELECT commodity_id,market_id,horizon_days,method,generated_at,latest_data_date,metrics_json,status FROM market_forecasts ORDER BY generated_at DESC LIMIT 100")
    return [{**dict(r), "metrics": json.loads(r["metrics_json"])} for r in rows]


@router.get("/admin/risks")
def risks(user: dict = Depends(security.require_roles("admin"))):
    rows = db.query("SELECT * FROM market_alerts ORDER BY created_at DESC LIMIT 100")
    return [{**dict(r), "evidence": json.loads(r["evidence_json"])} for r in rows]
