"""Review queue logic for the human validation UI.

Pure functions over the SQLite store, no Streamlit import, so the
queue behavior is unit-testable offline. The Streamlit app in app.py
is a thin rendering layer over these functions.

The queue is every case whose latest final decision routed to
human_review or document_chase and that no human has overridden yet.
An override appends a new audit row with source "human"; history is
never rewritten.
"""

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "kyb_cases.db"

HUMAN_DECISIONS = {"Approve", "Reject", "Request documents"}


def _connect(db_path):
    path = Path(db_path) if db_path else DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    from storage.audit import AUDIT_SCHEMA
    conn.executescript(AUDIT_SCHEMA)
    return conn


def latest_final_decisions(db_path=None):
    """Latest final-stage audit row per case, as dicts."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT a.* FROM decision_audit a "
            "JOIN (SELECT case_id, MAX(id) AS max_id FROM decision_audit "
            "      WHERE stage = 'final' GROUP BY case_id) latest "
            "ON a.id = latest.max_id").fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def human_queue(db_path=None):
    """Cases waiting on a human, oldest audit row first."""
    queue = []
    for row in latest_final_decisions(db_path):
        if row["source"] == "human":
            continue
        if row["route"] in ("human_review", "document_chase"):
            row = dict(row)
            row["reason_codes"] = json.loads(row["reason_codes"])
            row["detail"] = json.loads(row["detail"])
            queue.append(row)
    return sorted(queue, key=lambda r: r["id"])


def queue_summary(db_path=None):
    """Counts for the UI header: queue size by route and source."""
    queue = human_queue(db_path)
    by_route = {}
    by_source = {}
    for row in queue:
        by_route[row["route"]] = by_route.get(row["route"], 0) + 1
        by_source[row["source"]] = by_source.get(row["source"], 0) + 1
    return {"total": len(queue), "by_route": by_route,
            "by_source": by_source}


def case_detail(case_id, db_path=None):
    """Company, directors, and full audit history for one case."""
    conn = _connect(db_path)
    try:
        case = conn.execute(
            "SELECT * FROM cases WHERE case_id = ?",
            (case_id,)).fetchone()
        if case is None:
            return None
        directors = conn.execute(
            "SELECT full_name, date_of_birth, nationality, role "
            "FROM directors WHERE case_id = ?", (case_id,)).fetchall()
        history = conn.execute(
            "SELECT * FROM decision_audit WHERE case_id = ? "
            "ORDER BY id", (case_id,)).fetchall()
        return {
            "case": dict(case),
            "directors": [dict(d) for d in directors],
            "history": [dict(h) for h in history],
        }
    finally:
        conn.close()


def record_override(case_id, decision, note, db_path=None):
    """Append a human decision to the audit log. Returns row id."""
    if decision not in HUMAN_DECISIONS:
        raise ValueError("decision %r is not one of %s"
                         % (decision, sorted(HUMAN_DECISIONS)))
    from storage.audit import record_decision
    record = {
        "decision": decision,
        "reason_codes": ["HUMAN_OVERRIDE"],
        "route": "human_decided",
        "source": "human",
        "rationale": note,
    }
    return record_decision(case_id, "final", record, db_path=db_path)
