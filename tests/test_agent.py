"""Tests for the decision agent, validator, and audit log.

All model calls go through StubClient, so these run offline with no
API key. They cover the guardrails that matter: valid resolution,
invalid JSON fallback, Reject on ambiguous findings blocked, Approve
without covering citations blocked, invented citations blocked,
non-ambiguous routes never calling the model, and audit rows written.
"""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.decision_agent import decide  # noqa: E402
from agent.llm_client import StubClient  # noqa: E402
from agent.risk_scorer import score_case  # noqa: E402
from storage.audit import record_decision  # noqa: E402
from tools.registry import CompanyRegistry  # noqa: E402
from tools.sanctions import SanctionsList  # noqa: E402


def load(name):
    with open(ROOT / "data" / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def strip_labels(case):
    return {k: v for k, v in case.items()
            if k not in ("ground_truth_label", "expected_decision",
                         "expected_reason_codes", "signals")}


class AgentTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all_cases = load("cases.jsonl")
        cls.registry = CompanyRegistry.from_cases(cls.all_cases)
        cls.sanctions = SanctionsList.from_cases(cls.all_cases)

    def ambiguous_case(self, exclude_name_only=False):
        for case in self.all_cases:
            view = strip_labels(case)
            result = score_case(view, self.registry, self.sanctions)
            if result["route"] != "ambiguous":
                continue
            if (exclude_name_only
                    and "NAME_ONLY_SANCTIONS_MATCH"
                    in result["reason_codes"]):
                continue
            return view, result
        self.fail("no ambiguous case in dataset")

    def name_only_case(self):
        for case in self.all_cases:
            view = strip_labels(case)
            result = score_case(view, self.registry, self.sanctions)
            if "NAME_ONLY_SANCTIONS_MATCH" in result["reason_codes"]:
                return view, result
        self.fail("no name-only case in dataset")

    def auto_case(self):
        for case in self.all_cases:
            view = strip_labels(case)
            result = score_case(view, self.registry, self.sanctions)
            if result["route"] == "auto":
                return view, result
        self.fail("no auto case in dataset")


class TestDecisionAgent(AgentTestBase):
    def test_valid_approve_resolves_findings(self):
        view, scorer = self.ambiguous_case(exclude_name_only=True)
        findings = [c for c in scorer["reason_codes"]]
        reply = json.dumps({
            "decision": "Approve",
            "reason_codes": ["NAME_ONLY_RESOLVED_FALSE_POSITIVE"],
            "citations": findings,
            "rationale": "Evidence resolves every finding.",
        })
        final = decide(view, scorer, StubClient(reply))
        self.assertEqual(final["decision"], "Approve")
        self.assertEqual(final["source"], "agent")
        self.assertEqual(final["route"], "auto")

    def test_invalid_json_falls_back_to_human(self):
        view, scorer = self.ambiguous_case()
        final = decide(view, scorer, StubClient("not json at all"))
        self.assertEqual(final["decision"], "Review")
        self.assertEqual(final["source"], "agent_fallback")
        self.assertEqual(final["route"], "human_review")
        self.assertTrue(final["validation_errors"])

    def test_reject_on_ambiguous_findings_blocked(self):
        view, scorer = self.ambiguous_case()
        reply = json.dumps({
            "decision": "Reject",
            "reason_codes": ["ESCALATE_TO_HUMAN"],
            "citations": scorer["reason_codes"],
            "rationale": "Looks risky.",
        })
        final = decide(view, scorer, StubClient(reply))
        self.assertEqual(final["decision"], "Review")
        self.assertEqual(final["source"], "agent_fallback")

    def test_approve_without_covering_citations_blocked(self):
        view, scorer = self.ambiguous_case()
        reply = json.dumps({
            "decision": "Approve",
            "reason_codes": ["ACTIVITY_CLARIFIED"],
            "citations": [],
            "rationale": "Trust me.",
        })
        final = decide(view, scorer, StubClient(reply))
        self.assertEqual(final["decision"], "Review")
        self.assertEqual(final["source"], "agent_fallback")

    def test_invented_citation_blocked(self):
        view, scorer = self.ambiguous_case()
        reply = json.dumps({
            "decision": "Approve",
            "reason_codes": ["ACTIVITY_CLARIFIED"],
            "citations": scorer["reason_codes"] + ["MADE_UP_CODE"],
            "rationale": "Citing evidence that does not exist.",
        })
        final = decide(view, scorer, StubClient(reply))
        self.assertEqual(final["decision"], "Review")
        self.assertEqual(final["source"], "agent_fallback")

    def test_approve_with_name_only_sanctions_blocked(self):
        view, scorer = self.name_only_case()
        reply = json.dumps({
            "decision": "Approve",
            "reason_codes": ["NAME_ONLY_RESOLVED_FALSE_POSITIVE"],
            "citations": scorer["reason_codes"],
            "rationale": "Date of birth and nationality differ.",
        })
        final = decide(view, scorer, StubClient(reply))
        self.assertEqual(final["decision"], "Review")
        self.assertEqual(final["source"], "agent_fallback")

    def test_non_ambiguous_route_never_calls_model(self):
        view, scorer = self.auto_case()
        client = StubClient("should not be called")
        final = decide(view, scorer, client)
        self.assertEqual(final["source"], "rules")
        self.assertEqual(final["decision"], scorer["decision"])
        self.assertEqual(client.calls, [])


class TestAuditLog(unittest.TestCase):
    def test_record_decision_writes_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "audit.db"
            record = {
                "decision": "Approve",
                "reason_codes": ["NAME_ONLY_RESOLVED_FALSE_POSITIVE"],
                "route": "auto",
                "source": "agent",
            }
            row_id = record_decision("KYB-0001", "final", record,
                                     db_path=db)
            self.assertEqual(row_id, 1)
            conn = sqlite3.connect(db)
            rows = conn.execute(
                "SELECT case_id, stage, decision, source "
                "FROM decision_audit").fetchall()
            conn.close()
            self.assertEqual(rows,
                             [("KYB-0001", "final", "Approve", "agent")])


if __name__ == "__main__":
    unittest.main()
