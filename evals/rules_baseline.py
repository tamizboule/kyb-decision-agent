"""Rules-only baseline: score every case with the deterministic scorer.

Usage:
    python3 evals/rules_baseline.py

Prints accuracy on dev and holdout, the confusion counts, and how the
Review queue splits between document chase (customer must act) and
ambiguous (eligible for the LLM agent step). The scorer never sees
labels or signals; they are stripped before scoring and used only to
grade the result.
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.risk_scorer import score_case  # noqa: E402
from tools.registry import CompanyRegistry  # noqa: E402
from tools.sanctions import SanctionsList  # noqa: E402


def load(name):
    with open(ROOT / "data" / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def strip_labels(case):
    """Remove everything the decision code must not see."""
    view = {k: v for k, v in case.items()
            if k not in ("ground_truth_label", "expected_decision",
                         "expected_reason_codes", "signals")}
    return view


def evaluate(cases, registry, sanctions, label):
    confusion = Counter()
    routes = Counter()
    correct = 0
    for case in cases:
        result = score_case(strip_labels(case), registry, sanctions)
        confusion[(case["ground_truth_label"], result["decision"])] += 1
        routes[result["route"]] += 1
        if result["decision"] == case["ground_truth_label"]:
            correct += 1
        else:
            print("  MISS %s: truth %s, scorer %s %s" % (
                case["case_id"], case["ground_truth_label"],
                result["decision"], result["reason_codes"]))
    print("%s: %d/%d correct (%.0f%%)" % (
        label, correct, len(cases), 100 * correct / len(cases)))
    for truth in ("Approve", "Review", "Reject"):
        row = {pred: confusion[(truth, pred)]
               for pred in ("Approve", "Review", "Reject")}
        print("  truth %-8s -> %s" % (truth, row))
    print("  routes: %s" % dict(routes))
    return correct


def main():
    all_cases = load("cases.jsonl")
    registry = CompanyRegistry.from_cases(all_cases)
    sanctions = SanctionsList.from_cases(all_cases)
    evaluate(load("cases_dev.jsonl"), registry, sanctions, "dev")
    evaluate(load("cases_holdout.jsonl"), registry, sanctions, "holdout")


if __name__ == "__main__":
    main()
