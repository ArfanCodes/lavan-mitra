"""Market data domain services.

This module never invents a price.  Source records are kept separately from
derived indicators and forecasts so the UI can describe each honestly.
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import date, timedelta

from app import db


def prices(commodity: str, market_id: str | None = None, days: int = 30) -> list[dict]:
    since = (date.today() - timedelta(days=days)).isoformat()
    sql = "SELECT * FROM market_prices WHERE commodity_id = ? AND observation_date >= ?"
    params: list = [commodity, since]
    if market_id:
        sql += " AND market_id = ?"
        params.append(market_id)
    sql += " ORDER BY observation_date"
    return [dict(r) for r in db.query(sql, tuple(params))]


def overview(commodity: str, market_id: str | None = None) -> dict:
    rows = prices(commodity, market_id, 365)
    if not rows:
        return {"status": "unavailable", "reason": "No verified market observations have been ingested for this crop and market.", "observations": []}
    latest = rows[-1]
    previous = rows[-2] if len(rows) > 1 else None
    change = None if not previous or previous["modal_price"] == 0 else round(100 * (latest["modal_price"] - previous["modal_price"]) / previous["modal_price"], 2)
    return {"status": "available", "latest": latest, "previous": previous, "daily_change_pct": change,
            "observations": rows, "data_label": "latest published observation"}


def _linear_forecast(values: list[float], horizon: int) -> tuple[list[float], float, float]:
    n = len(values)
    xbar = (n - 1) / 2
    ybar = sum(values) / n
    denom = sum((i - xbar) ** 2 for i in range(n))
    slope = sum((i - xbar) * (v - ybar) for i, v in enumerate(values)) / denom if denom else 0.0
    intercept = ybar - slope * xbar
    residuals = [v - (intercept + slope * i) for i, v in enumerate(values)]
    sigma = statistics.stdev(residuals) if len(residuals) > 1 else 0.0
    return ([round(max(0, intercept + slope * (n + i)), 2) for i in range(horizon)], slope, sigma)


def forecast(commodity: str, market_id: str, horizon_days: int) -> dict:
    """A transparent trend baseline with chronological holdout validation.

    It is deliberately unavailable until enough daily source observations exist;
    this is safer than extrapolating a handful of quoted prices.
    """
    rows = prices(commodity, market_id, 730)
    values = [float(r["modal_price"]) for r in rows]
    if len(values) < 30:
        return {"status": "insufficient_data", "reason": "At least 30 dated verified observations are required for a forecast.", "required_observations": 30, "available_observations": len(values)}
    holdout = min(14, max(7, len(values) // 5))
    train, actual = values[:-holdout], values[-holdout:]
    predicted, _, _ = _linear_forecast(train, holdout)
    mae = sum(abs(a - p) for a, p in zip(actual, predicted)) / holdout
    rmse = math.sqrt(sum((a - p) ** 2 for a, p in zip(actual, predicted)) / holdout)
    mape = 100 * sum(abs(a - p) / a for a, p in zip(actual, predicted) if a) / max(1, sum(1 for a in actual if a))
    future, slope, sigma = _linear_forecast(values, horizon_days)
    confidence = "high" if mape <= 10 else "medium" if mape <= 25 else "low"
    return {"status": "available", "method": "linear trend baseline", "horizon_days": horizon_days,
            "forecast": future, "lower": [round(max(0, p - 1.96 * sigma), 2) for p in future],
            "upper": [round(p + 1.96 * sigma, 2) for p in future], "confidence": confidence,
            "latest_data_date": rows[-1]["observation_date"], "training_period": [rows[0]["observation_date"], rows[-1 - holdout]["observation_date"]],
            "backtest": {"method": "chronological holdout", "observations": holdout, "mae": round(mae, 2), "rmse": round(rmse, 2), "mape": round(mape, 2)},
            "trend_per_observation": round(slope, 3)}


def crash_risk(commodity: str, market_id: str) -> dict:
    rows = prices(commodity, market_id, 365)
    values = [float(r["modal_price"]) for r in rows]
    if len(values) < 15:
        return {"status": "insufficient_data", "reason": "At least 15 observations are required to evaluate market risk."}
    changes = [(values[i] - values[i - 1]) / values[i - 1] * 100 for i in range(1, len(values)) if values[i - 1] > 0]
    recent = sum(changes[-7:]) / min(7, len(changes))
    baseline = sorted(changes)[max(0, int(len(changes) * .1) - 1)]
    if recent >= 0 or recent > baseline:
        return {"status": "normal", "recent_change_pct": round(recent, 2), "threshold_method": "crop-market historical 10th-percentile daily change"}
    level = "critical" if recent <= min(baseline * 2, -10) else "warning"
    return {"status": "risk", "level": level, "recent_change_pct": round(recent, 2), "historical_threshold_pct": round(baseline, 2),
            "kind": "observed decline", "evidence": "Recent published modal prices are below this crop-market's historical downside pattern."}


def best_market(commodity: str, quantity_q: float, origin_km: dict[str, float], transport_per_km: float, handling_per_q: float, fee_pct: float) -> dict:
    rows = db.query("SELECT p.* FROM market_prices p JOIN (SELECT market_id, MAX(observation_date) d FROM market_prices WHERE commodity_id=? GROUP BY market_id) x ON x.market_id=p.market_id AND x.d=p.observation_date WHERE p.commodity_id=?", (commodity, commodity))
    options = []
    for r in rows:
        d = dict(r)
        if d["market_id"] not in origin_km:
            continue
        gross = float(d["modal_price"]) * quantity_q
        transport = origin_km[d["market_id"]] * transport_per_km
        handling = quantity_q * handling_per_q
        fees = gross * fee_pct / 100
        options.append({"market_id": d["market_id"], "observation_date": d["observation_date"], "modal_price": d["modal_price"], "gross_revenue": round(gross, 2), "transport": round(transport, 2), "handling": round(handling, 2), "market_fees": round(fees, 2), "net_realisation": round(gross - transport - handling - fees, 2)})
    if not options:
        return {"status": "unavailable", "reason": "No compatible, verified price and distance records are available for the requested markets."}
    options.sort(key=lambda x: x["net_realisation"], reverse=True)
    return {"status": "available", "recommendation": options[0], "options": options, "notice": "Buyer availability is not inferred from price data."}


def storage_analysis(quantity_q: float, current_price: float, future_price: float, days: int, storage_per_q_day: float, finance_pct: float, loss_pct: float, selling_cost: float) -> dict:
    sell_now = quantity_q * current_price - selling_cost
    future_value = quantity_q * future_price * (1 - loss_pct / 100)
    storage = quantity_q * days * storage_per_q_day
    finance = quantity_q * current_price * finance_pct / 100 * days / 365
    store_net = future_value - storage - finance - selling_cost
    break_even = (sell_now + storage + finance + selling_cost) / (quantity_q * (1 - loss_pct / 100))
    return {"sell_now_net": round(sell_now, 2), "store_net": round(store_net, 2), "difference": round(store_net - sell_now, 2), "break_even_future_price": round(break_even, 2), "assumptions": {"storage_days": days, "loss_pct": loss_pct, "warehouse_availability": "not verified"}}
