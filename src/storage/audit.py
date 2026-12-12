"""Audit log: every decision stage written to SQLite.

One row per decision event, so a case decided by rules then resolved
by the agent keeps both records. The detail column holds the full
JSON record, including model, token usage, latency, citations, and
any validation errors that forced a human fallback.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "kyb_cases.db"

AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS decision_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    stage TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason_codes TEXT NOT NULL,
    route TEXT NOT NULL,
    source TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_case
    ON decision_audit (case_id);
"""


def record_decision(case_id, stage, record, db_path=None):
    """Append one decision event to the audit log. Returns row id."""
    path = Path(db_path) if db_path else DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(AUDIT_SCHEMA)
        cursor = conn.execute(
            "INSERT INTO decision_audit "
            "(case_id, recorded_at, stage, decision, reason_codes, "
            "route, source, detail) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (case_id,
             datetime.now(timezone.utc).isoformat(),
             stage,
             record["decision"],
             json.dumps(record["reason_codes"]),
             record["route"],
             record["source"],
             json.dumps(record, sort_keys=True, default=str)))
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()
