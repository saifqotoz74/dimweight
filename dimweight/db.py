from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS shipments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    carrier TEXT NOT NULL,
    invoice_number TEXT,
    invoice_date TEXT,
    tracking TEXT NOT NULL,
    service_purchased TEXT,
    service_billed TEXT,
    ship_date TEXT,
    zone TEXT,
    billed_weight REAL,
    actual_weight REAL,
    length REAL, width REAL, height REAL,
    address_type TEXT,
    address_corrected INTEGER DEFAULT 0,
    promised_date TEXT,
    delivered_at TEXT,
    charges TEXT DEFAULT '[]',
    total_charge REAL DEFAULT 0,
    created_at TEXT,
    UNIQUE(carrier, invoice_number, tracking, total_charge)
);
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id INTEGER NOT NULL REFERENCES shipments(id) ON DELETE CASCADE,
    rule TEXT NOT NULL,
    severity TEXT,
    amount REAL DEFAULT 0,
    confidence TEXT DEFAULT 'estimate',
    detail TEXT,
    status TEXT DEFAULT 'open',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id INTEGER NOT NULL REFERENCES findings(id) ON DELETE CASCADE,
    carrier TEXT,
    tracking TEXT,
    amount REAL,
    body TEXT,
    status TEXT DEFAULT 'draft',
    filed_at TEXT,
    decided_at TEXT,
    recovered REAL DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT, actor TEXT, action TEXT, entity TEXT, detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_find_ship ON findings(shipment_id);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path=None):
    p = Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init(conn):
    conn.executescript(SCHEMA)
    conn.commit()


def j(v):
    return json.dumps(v, ensure_ascii=False)


def uj(v, default=None):
    if v in (None, ""):
        return default
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default
