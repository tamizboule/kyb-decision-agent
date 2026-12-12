"""Rules plus agent eval: the full pipeline scorecard.

Usage:
    ANTHROPIC_API_KEY=... python3 evals/agent_eval.py

Runs the deterministic scorer on every case, sends only the ambiguous
route to the LLM agent, validates the output, and falls back to human
review on anything invalid. Prints accuracy on dev and holdout, the
confusion counts, how much of the human queue the agent clears, agent
call count, latency, token usage, and an estimated cost.

Cost uses the per-million-token prices below. They are estimates for
the default model, override with ANTHROPIC_INPUT_PRICE_PER_MTOK and
ANTHROPIC_OUTPUT_PRICE_PER_MTOK if your model or pricing differs.
Every decision is written to the audit log in data/kyb_cases.db.
Labels are stripped before scoring and used only to grade.
"""

import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.decision_agent import decide  # noqa: E402
from agent.llm_client import AnthropicClient  # noqa: E402
from agent.risk_scorer import score_case  # noqa: E402
from storage.audit import record_decision  # noqa: E402
from tools.registry import CompanyRegistry  # noqa: E402
from tools.sanctions import SanctionsList  # noqa: E402

INPUT_PRICE_PER_MTOK = float(
    os.environ.get("ANTHROPIC_INPUT_PRICE_PER_MTOK", "3.0"))
OUTPUT_PRICE_PER_MTOK = float(
    os.environ.get("ANTHROPIC_OUTPUT_PRICE_PER_MTOK", "15.0"))


def load(name):
    with open(ROOT / "data" / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def strip_labels(case):
    return {k: v for k, v in case.items()
            if k not in ("ground_truth_label", "expected_decision",
                         "expected_reason_codes", "signals")}


def evaluate(cases, registry, sanctions, client, label):
    confusion = Counter()
    routes = Counter()
    sources = Counter()
    correct = 0
    agent_calls = 0
    fallbacks = 0
    latencies = []
    input_tokens = 0
    output_tokens = 0
    for case in cases:
        view = strip_labels(case)
        scorer_result = score_case(view, registry, sanctions)
        record_decision(case["case_id"], "rules", dict(
            scorer_result, source="rules"))
        final = decide(view, scorer_result, client)
        record_decision(case["case_id"], "final", final)
        confusion[(case["ground_truth_label"], final["decision"])] += 1
        routes[final["route"]] += 1
        sources[final["source"]] += 1
        if final["source"] in ("agent", "agent_fallback"):
            agent_calls += 1
            latencies.append(final["latency_ms"] or 0)
            input_tokens += final["input_tokens"] or 0
            output_tokens += final["output_tokens"] or 0
        if final["source"] == "agent_fallback":
            fallbacks += 1
        if final["decision"] == case["ground_truth_label"]:
            correct += 1
        else:
            print("  MISS %s: truth %s, final %s via %s %s" % (
                case["case_id"], case["ground_truth_label"],
                final["decision"], final["source"],
                final["reason_codes"]))
    print("%s: %d/%d correct (%.0f%%)" % (
        label, correct, len(cases), 100 * correct / len(cases)))
    for truth in ("Approve", "Review", "Reject"):
        row = {pred: confusion[(truth, pred)]
               for pred in ("Approve", "Review", "Reject")}
        print("  truth %-8s -> %s" % (truth, row))
    print("  routes: %s" % dict(routes))
    print("  sources: %s" % dict(sources))
    human_queue = routes["human_review"] + routes["document_chase"]
    print("  human queue: %d of %d (%.0f%% auto-decided)" % (
        human_queue, len(cases),
        100 * routes["auto"] / len(cases)))
    if agent_calls:
        cost = (input_tokens * INPUT_PRICE_PER_MTOK
                + output_tokens * OUTPUT_PRICE_PER_MTOK) / 1_000_000
        print("  agent calls: %d, fallbacks: %d, avg latency: %d ms"
              % (agent_calls, fallbacks,
                 sum(latencies) // len(latencies)))
        print("  tokens: %d in, %d out, est. cost: $%.4f "
              "($%.4f per agent case)"
              % (input_tokens, output_tokens, cost,
                 cost / agent_calls))
    return correct


def main():
    try:
        client = AnthropicClient()
    except RuntimeError as exc:
        print(str(exc))
        return 1
    print("model: %s" % client.model)
    all_cases = load("cases.jsonl")
    registry = CompanyRegistry.from_cases(all_cases)
    sanctions = SanctionsList.from_cases(all_cases)
    evaluate(load("cases_dev.jsonl"), registry, sanctions, client, "dev")
    evaluate(load("cases_holdout.jsonl"), registry, sanctions, client,
             "holdout")
    return 0


if __name__ == "__main__":
    sys.exit(main())
