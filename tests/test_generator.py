"""Tests for the Session 1 generator output.

Standard library only (unittest). No pytest dependency.

Run from the repo root:
    python3 -m unittest discover -s tests -v
"""

import json
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

LABELS = {"Approve", "Review", "Reject"}
SANCTIONS_TYPES = {"none", "name_only", "confirmed"}
STATUSES = {"active", "dissolved"}
REGISTRY_MATCHES = {"exact", "partial", "mismatch"}


def _load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


class TestGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = _load("cases.jsonl")
        cls.dev = _load("cases_dev.jsonl")
        cls.holdout = _load("cases_holdout.jsonl")

    def test_exactly_100_cases(self):
        self.assertEqual(len(self.cases), 100)

    def test_label_distribution_50_30_20(self):
        counts = Counter(c["ground_truth_label"] for c in self.cases)
        self.assertEqual(counts["Approve"], 50)
        self.assertEqual(counts["Review"], 30)
        self.assertEqual(counts["Reject"], 20)

    def test_dev_holdout_split(self):
        self.assertEqual(len(self.dev), 70)
        self.assertEqual(len(self.holdout), 30)
        dev_counts = Counter(c["ground_truth_label"] for c in self.dev)
        holdout_counts = Counter(
            c["ground_truth_label"] for c in self.holdout)
        self.assertEqual(
            (dev_counts["Approve"], dev_counts["Review"], dev_counts["Reject"]),
            (35, 21, 14))
        self.assertEqual(
            (holdout_counts["Approve"], holdout_counts["Review"],
             holdout_counts["Reject"]),
            (15, 9, 6))

    def test_dev_plus_holdout_is_100_and_disjoint(self):
        dev_ids = {c["case_id"] for c in self.dev}
        holdout_ids = {c["case_id"] for c in self.holdout}
        all_ids = {c["case_id"] for c in self.cases}
        self.assertEqual(dev_ids & holdout_ids, set())
        self.assertEqual(dev_ids | holdout_ids, all_ids)
        self.assertEqual(len(dev_ids) + len(holdout_ids), 100)

    def test_case_ids_unique(self):
        ids = [c["case_id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_labels_and_sanctions_types_in_allowed_values(self):
        for case in self.cases:
            self.assertIn(case["ground_truth_label"], LABELS)
            self.assertIn(case["expected_decision"], LABELS)
            self.assertEqual(
                case["expected_decision"], case["ground_truth_label"])
            self.assertIn(
                case["signals"]["sanctions_match_type"], SANCTIONS_TYPES)
            self.assertIn(case["company"]["status"], STATUSES)
            self.assertIn(case["signals"]["registry_match"], REGISTRY_MATCHES)
            self.assertTrue(case["expected_reason_codes"])

    def test_no_approve_with_confirmed_sanctions_or_missing_documents(self):
        for case in self.cases:
            if case["ground_truth_label"] == "Approve":
                self.assertNotEqual(
                    case["signals"]["sanctions_match_type"], "confirmed")
                self.assertEqual(case["dossier"]["documents_missing"], [])
                self.assertEqual(case["dossier"]["documents_expired"], [])
                self.assertEqual(case["company"]["status"], "active")
                self.assertEqual(case["signals"]["registry_match"], "exact")

    def test_reject_cases_have_a_reject_reason(self):
        reject_codes = {
            "CONFIRMED_SANCTIONS_MATCH",
            "DISSOLVED_COMPANY",
            "INCOHERENT_VOLUME",
            "PROHIBITED_ACTIVITY",
        }
        for case in self.cases:
            if case["ground_truth_label"] == "Reject":
                self.assertTrue(
                    set(case["expected_reason_codes"]) & reject_codes,
                    case["case_id"])


if __name__ == "__main__":
    unittest.main()
