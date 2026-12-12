"""Tests for the registry/sanctions mocks and the deterministic scorer.

Run from the repo root:
    python3 -m unittest discover -s tests -v
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.risk_scorer import score_case  # noqa: E402
from tools.registry import CompanyRegistry  # noqa: E402
from tools.sanctions import SanctionsList  # noqa: E402


def _load(name):
    with open(ROOT / "data" / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _strip(case):
    return {k: v for k, v in case.items()
            if k not in ("ground_truth_label", "expected_decision",
                         "expected_reason_codes", "signals")}


class TestToolsAndScorer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = _load("cases.jsonl")
        cls.registry = CompanyRegistry.from_cases(cls.cases)
        cls.sanctions = SanctionsList.from_cases(cls.cases)
        cls.results = {
            c["case_id"]: score_case(_strip(c), cls.registry, cls.sanctions)
            for c in cls.cases
        }

    def test_scorer_needs_no_labels_or_signals(self):
        case = _strip(self.cases[0])
        self.assertNotIn("signals", case)
        result = score_case(case, self.registry, self.sanctions)
        self.assertIn(result["decision"], ("Approve", "Review", "Reject"))
        self.assertTrue(result["evidence"])
        for item in result["evidence"]:
            self.assertTrue(item["source"])
            self.assertTrue(item["detail"])

    def test_rules_baseline_accuracy(self):
        correct = sum(
            1 for c in self.cases
            if self.results[c["case_id"]]["decision"] == c["ground_truth_label"])
        # 99/100: one clean case (KYB-0049) shares a director name with a
        # sanctions entry from another case, so screening correctly flags
        # a name-only false positive and routes it to Review.
        self.assertEqual(correct, 99)

    def test_no_false_approve_or_false_reject(self):
        for case in self.cases:
            decision = self.results[case["case_id"]]["decision"]
            if case["ground_truth_label"] == "Reject":
                self.assertEqual(decision, "Reject", case["case_id"])
            if decision == "Approve":
                self.assertEqual(
                    case["ground_truth_label"], "Approve", case["case_id"])

    def test_confirmed_sanctions_always_reject(self):
        for case in self.cases:
            if case["signals"]["sanctions_match_type"] == "confirmed":
                result = self.results[case["case_id"]]
                self.assertEqual(result["decision"], "Reject")
                self.assertIn("CONFIRMED_SANCTIONS_MATCH", result["reason_codes"])

    def test_name_only_never_auto_decided(self):
        for case in self.cases:
            if case["signals"]["sanctions_match_type"] == "name_only":
                result = self.results[case["case_id"]]
                self.assertEqual(result["decision"], "Review")
                self.assertEqual(result["route"], "ambiguous")

    def test_document_cases_route_to_document_chase(self):
        for case in self.cases:
            if case["dossier"]["documents_missing"] or \
                    case["dossier"]["documents_expired"]:
                result = self.results[case["case_id"]]
                self.assertEqual(result["decision"], "Review")
                self.assertEqual(result["route"], "document_chase")

    def test_registry_partial_and_dissolved_via_tool(self):
        for case in self.cases:
            company = case["company"]
            lookup = self.registry.lookup(
                company["registration_number"], company["legal_name"])
            self.assertEqual(lookup["match"], case["signals"]["registry_match"])
            self.assertEqual(lookup["record"]["status"], company["status"])

    def test_unknown_registration_number_is_mismatch(self):
        lookup = self.registry.lookup("REG-99999999", "Nope Ltd")
        self.assertFalse(lookup["found"])
        self.assertEqual(lookup["match"], "mismatch")


if __name__ == "__main__":
    unittest.main()
