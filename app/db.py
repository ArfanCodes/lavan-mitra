"""SQLite storage. Every query uses parameters (never string formatting) to prevent SQL injection."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager

from app import config

_local = threading.local()

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('officer','planner','nutrition','admin')),
    district_id TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until REAL NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf_token TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    ref_code TEXT NOT NULL UNIQUE,
    district_id TEXT NOT NULL,
    phone_enc TEXT NOT NULL,
    phone_hash TEXT NOT NULL,
    phone_last2 TEXT NOT NULL,
    language TEXT NOT NULL,
    question_text TEXT NOT NULL,
    from_voice INTEGER NOT NULL DEFAULT 0,
    context_json TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','answered','closed')),
    consent INTEGER NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_questions_district ON questions(district_id, status);
CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    officer_id INTEGER NOT NULL REFERENCES users(id),
    reply_text TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS advisories (
    id INTEGER PRIMARY KEY,
    district_id TEXT NOT NULL,
    author_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_adv_district ON advisories(district_id, active, expires_at);
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY,
    officer_id INTEGER NOT NULL REFERENCES users(id),
    district_id TEXT NOT NULL,
    village TEXT NOT NULL,
    crop_advised TEXT NOT NULL,
    farmers_count INTEGER NOT NULL DEFAULT 1,
    notes TEXT,
    visit_date TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY,
    district_id TEXT NOT NULL,
    ref_code TEXT,
    crop_id TEXT NOT NULL,
    season TEXT NOT NULL,
    year INTEGER NOT NULL,
    yield_q_acre REAL,
    predicted_q_acre REAL,
    problems TEXT,
    note TEXT,
    status TEXT NOT NULL DEFAULT 'reported' CHECK (status IN ('reported','verified','rejected')),
    verified_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS soil_tests (
    id INTEGER PRIMARY KEY,
    ref_code TEXT NOT NULL UNIQUE,
    district_id TEXT NOT NULL,
    phone_enc TEXT NOT NULL,
    phone_hash TEXT NOT NULL,
    phone_last2 TEXT NOT NULL,
    language TEXT NOT NULL,
    village TEXT,
    crop TEXT,
    season TEXT,
    salt_signs TEXT,
    status TEXT NOT NULL DEFAULT 'requested' CHECK (status IN ('requested','visit_scheduled','sample_collected','results_ready','closed')),
    visit_date TEXT,
    results_json TEXT,
    result_source TEXT,
    officer_note TEXT,
    officer_id INTEGER REFERENCES users(id),
    history_json TEXT NOT NULL DEFAULT '[]',
    consent INTEGER NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_soil_district ON soil_tests(district_id, status);
-- Market intelligence keeps source observations, derived forecasts and source
-- configuration separate. No fixture price data is seeded in production.
CREATE TABLE IF NOT EXISTS market_sources (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    base_url TEXT,
    status TEXT NOT NULL DEFAULT 'unconfigured' CHECK (status IN ('unconfigured','healthy','failed','disabled')),
    last_success_at REAL,
    last_error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS commodity_mappings (
    id INTEGER PRIMARY KEY,
    crop_id TEXT NOT NULL,
    variety TEXT NOT NULL DEFAULT '',
    grade TEXT NOT NULL DEFAULT '',
    source_id INTEGER NOT NULL REFERENCES market_sources(id),
    source_commodity_id TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    UNIQUE(source_id, source_commodity_id, variety, grade)
);
CREATE TABLE IF NOT EXISTS market_prices (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES market_sources(id),
    source_record_id TEXT,
    commodity_id TEXT NOT NULL,
    variety TEXT NOT NULL DEFAULT '',
    grade TEXT NOT NULL DEFAULT '',
    market_id TEXT NOT NULL,
    country_code TEXT NOT NULL DEFAULT 'IN',
    currency TEXT NOT NULL,
    unit TEXT NOT NULL,
    price_type TEXT NOT NULL CHECK (price_type IN ('minimum','maximum','modal','benchmark')),
    minimum_price REAL,
    maximum_price REAL,
    modal_price REAL NOT NULL,
    arrivals_qty REAL,
    observation_date TEXT NOT NULL,
    publication_date TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'verified' CHECK (verification_status IN ('pending','verified','rejected')),
    created_at REAL NOT NULL,
    UNIQUE(source_id, source_record_id)
);
CREATE INDEX IF NOT EXISTS idx_market_prices_lookup ON market_prices(commodity_id, market_id, observation_date);
CREATE TABLE IF NOT EXISTS market_forecasts (
    id INTEGER PRIMARY KEY,
    commodity_id TEXT NOT NULL,
    market_id TEXT NOT NULL,
    horizon_days INTEGER NOT NULL,
    method TEXT NOT NULL,
    generated_at REAL NOT NULL,
    latest_data_date TEXT NOT NULL,
    forecast_json TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('available','insufficient_data','failed')),
    UNIQUE(commodity_id, market_id, horizon_days, generated_at)
);
CREATE TABLE IF NOT EXISTS market_alerts (
    id INTEGER PRIMARY KEY,
    commodity_id TEXT NOT NULL,
    market_id TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('watch','warning','critical')),
    kind TEXT NOT NULL CHECK (kind IN ('observed_decline','forecast_risk')),
    evidence_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','reviewed','dismissed')),
    created_at REAL NOT NULL,
    reviewed_by INTEGER REFERENCES users(id),
    reviewed_at REAL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    user_id INTEGER,
    action TEXT NOT NULL,
    target TEXT,
    ip TEXT,
    created_at REAL NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(config.DB_PATH), timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        _local.conn = conn
    return conn


@contextmanager
def transaction():
    conn = connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def init() -> None:
    connect().executescript(SCHEMA)


def query(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    return connect().execute(sql, params).fetchall()


def query_one(sql: str, params: tuple = ()):
    return connect().execute(sql, params).fetchone()


def execute(sql: str, params: tuple = ()) -> int:
    cur = connect().execute(sql, params)
    return cur.lastrowid
