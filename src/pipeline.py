"""Run the full decision pipeline and write the audit log.

Usage, from the repo root:
    python3 src/storage/load_cases.py
    python3 src/pipeline.py            # rules only
    ANTHROPIC_API_KEY=... python3 src/pipeline.py --agent

Scores every case, writes a rules-stage and a final-stage audit row
per case, and prints the route summary. Without --agent, ambiguous
cases land in the human review queue as Review, which is what makes
the Streamlit UI useful on a machine with no API key. With --agent,
ambiguous cases go through the LLM agent and validator first.
Labels are stripped before scoring.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.decision_agent import decide  # noqa: E402
from agent.risk_scorer import score_case  # noqa: E402
from storage.audit import record_decision  # noqa: E402
from tools.registry import CompanyRegistry  # noqa: E402
from tools.sanctions import SanctionsList  # noqa: E402


def load_cases():
    with open(ROOT / "data" / "cases.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def strip_labels(case):
    return {k: v for k, v in case.items()
            if k not in ("ground_truth_label", "expected_decision",
                         "expected_reason_codes", "signals")}


def run_pipeline(cases, registry, sanctions, client=None,
                 db_path=None):
    """Score all cases, write audit rows, return route counts."""
    routes = Counter()
    for case in cases:
        view = strip_labels(case)
        scorer_result = score_case(view, registry, sanctions)
        record_decision(case["case_id"], "rules",
                        dict(scorer_result, source="rules"),
                        db_path=db_path)
        if client is not None:
            final = decide(view, scorer_result, client)
        elif scorer_result["route"] == "ambiguous":
            final = {
                "decision": "Review",
                "reason_codes": scorer_result["reason_codes"],
                "route": "human_review",
                "source": "rules",
                "citations": [item["code"] for item
                              in scorer_result["evidence"]],
                "rationale": "Ambiguous case, no agent run. "
                             "Human review required.",
                "validation_errors": [],
            }
        else:
            final = decide(view, scorer_result, client=None)
        record_decision(case["case_id"], "final", final,
                        db_path=db_path)
        routes[final["route"]] += 1
    return routes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", action="store_true",
                        help="resolve ambiguous cases with the LLM "
                             "agent, needs ANTHROPIC_API_KEY")
    args = parser.parse_args()
    client = None
    if args.agent:
        from agent.llm_client import AnthropicClient
        try:
            client = AnthropicClient()
        except RuntimeError as exc:
            print(str(exc))
            return 1
        print("agent model: %s" % client.model)
    cases = load_cases()
    registry = CompanyRegistry.from_cases(cases)
    sanctions = SanctionsList.from_cases(cases)
    routes = run_pipeline(cases, registry, sanctions, client=client)
    print("scored %d cases, routes: %s" % (len(cases), dict(routes)))
    print("review queue: streamlit run src/ui/app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
