"""Tests for the review queue logic, no Streamlit needed.

Seeds a temp SQLite store with one case and audit rows, then checks
queue membership, summary counts, case detail, and that a human
override removes the case from the queue without rewriting history.
"""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from storage.audit import record_decision  # noqa: E402
from ui.review import (  # noqa: E402
    case_detail, human_queue, queue_summary, record_override)


class ReviewQueueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "kyb.db"
        schema = (ROOT / "src" / "storage" / "schema.sql").read_text()
        conn = sqlite3.connect(self.db)
        conn.executescript(schema)
        conn.execute(
            "INSERT INTO cases (case_id, created_at, ground_truth_label,"
            " expected_decision, expected_reason_codes, legal_name,"
            " registration_number, country, incorporation_date, status,"
            " activity_code, documents_present, documents_missing,"
            " documents_expired, expected_monthly_volume,"
            " expected_countries, sanctions_match_type,"
            " sanctions_match_detail, registry_match, registry_note)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("KYB-0001", "2026-11-26", "Review", "Review",
             '["NAME_ONLY_SANCTIONS_MATCH"]', "Acme Ltd", "REG-1", "NL",
             "2015-01-01", "active", "SOFTWARE", "[]", "[]", "[]",
             50000, '["NL"]', "name_only", None, "exact", None))
        conn.commit()
        conn.close()

    def tearDown(self):
        self.tmp.cleanup()

    def seed_final(self, decision="Review", route="human_review",
                   source="agent"):
        return record_decision("KYB-0001", "final", {
            "decision": decision,
            "reason_codes": ["ESCALATE_TO_HUMAN"],
            "route": route,
            "source": source,
            "rationale": "Sanctions hit, human must check.",
            "validation_errors": [],
        }, db_path=self.db)

    def test_case_waits_in_queue(self):
        self.seed_final()
        queue = human_queue(db_path=self.db)
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["case_id"], "KYB-0001")
        self.assertEqual(queue[0]["reason_codes"],
                         ["ESCALATE_TO_HUMAN"])

    def test_auto_decision_not_in_queue(self):
        self.seed_final(decision="Approve", route="auto",
                        source="rules")
        self.assertEqual(human_queue(db_path=self.db), [])

    def test_summary_counts(self):
        self.seed_final()
        summary = queue_summary(db_path=self.db)
        self.assertEqual(summary["total"], 1)
        self.assertEqual(summary["by_route"], {"human_review": 1})
        self.assertEqual(summary["by_source"], {"agent": 1})

    def test_override_removes_from_queue_and_keeps_history(self):
        self.seed_final()
        record_override("KYB-0001", "Approve",
                        "Checked, false positive.", db_path=self.db)
        self.assertEqual(human_queue(db_path=self.db), [])
        detail = case_detail("KYB-0001", db_path=self.db)
        self.assertEqual(detail["case"]["legal_name"], "Acme Ltd")
        self.assertEqual(len(detail["history"]), 2)
        self.assertEqual(detail["history"][-1]["source"], "human")
        self.assertEqual(detail["history"][-1]["decision"], "Approve")

    def test_override_rejects_unknown_decision(self):
        with self.assertRaises(ValueError):
            record_override("KYB-0001", "Maybe", "", db_path=self.db)

    def test_unknown_case_detail_is_none(self):
        self.assertIsNone(case_detail("KYB-9999", db_path=self.db))


if __name__ == "__main__":
    unittest.main()
