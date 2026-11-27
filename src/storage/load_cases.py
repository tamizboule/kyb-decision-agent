"""Load the 100 synthetic KYB cases into SQLite.

Standard library only (sqlite3). Creates the database from
src/storage/schema.sql and loads every case from data/cases.jsonl.

Usage:
    python3 src/storage/load_cases.py
    python3 src/storage/load_cases.py --db data/kyb_cases.db --cases data/cases.jsonl

The database file is not committed. See .gitignore.
"""

import argparse
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "kyb_cases.db"
DEFAULT_CASES = ROOT / "data" / "cases.jsonl"
DEFAULT_SCHEMA = Path(__file__).resolve().parent / "schema.sql"


def load(db_path, cases_path, schema_path):
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema_path.read_text(encoding="utf-8"))
        with open(cases_path, encoding="utf-8") as f:
            cases = [json.loads(line) for line in f if line.strip()]
        for case in cases:
            company = case["company"]
            dossier = case["dossier"]
            signals = case["signals"]
            conn.execute(
                "INSERT INTO cases ("
                "case_id, created_at, ground_truth_label, expected_decision,"
                " expected_reason_codes, legal_name, registration_number,"
                " country, incorporation_date, status, activity_code,"
                " documents_present, documents_missing, documents_expired,"
                " expected_monthly_volume, expected_countries,"
                " sanctions_match_type, sanctions_match_detail,"
                " registry_match, registry_note"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    case["case_id"],
                    case["created_at"],
                    case["ground_truth_label"],
                    case["expected_decision"],
                    json.dumps(case["expected_reason_codes"]),
                    company["legal_name"],
                    company["registration_number"],
                    company["country"],
                    company["incorporation_date"],
                    company["status"],
                    company["activity_code"],
                    json.dumps(dossier["documents_present"]),
                    json.dumps(dossier["documents_missing"]),
                    json.dumps(dossier["documents_expired"]),
                    dossier["expected_monthly_volume"],
                    json.dumps(dossier["expected_countries"]),
                    signals["sanctions_match_type"],
                    signals["sanctions_match_detail"],
                    signals["registry_match"],
                    signals["registry_note"],
                ),
            )
            for director in case["directors"]:
                conn.execute(
                    "INSERT INTO directors "
                    "(case_id, full_name, date_of_birth, nationality, role) "
                    "VALUES (?,?,?,?,?)",
                    (
                        case["case_id"],
                        director["full_name"],
                        director["date_of_birth"],
                        director["nationality"],
                        director["role"],
                    ),
                )
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        print("Loaded %d cases into %s" % (total, db_path))
        return total
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    args = parser.parse_args()
    load(args.db, args.cases, args.schema)


if __name__ == "__main__":
    main()
