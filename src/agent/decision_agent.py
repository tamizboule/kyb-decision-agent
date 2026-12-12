"""Decision agent: LLM resolution of ambiguous KYB cases.

Only cases the deterministic scorer routed as ambiguous reach the
agent. Auto decisions and document chase never call the model. The
agent sees the dossier and the scorer evidence, never labels or
dataset signals. Its output must pass the validator; anything invalid
falls back to human review with the errors recorded for audit.
"""

import json

from agent.validator import AGENT_REASON_CODES, validate_agent_output

SYSTEM_PROMPT = """You are a KYB (know your business) analyst resolving \
ambiguous onboarding cases for a payments company.

A deterministic rules engine has already scored the case and flagged \
ambiguous findings. Your job is to decide, from the dossier and the \
cited evidence only, whether those findings are resolved.

Rules you must follow:
- Decide Approve only if every ambiguous finding is resolved by the \
evidence.
- A name-only sanctions match can never be approved by you, however \
clear the false positive looks. Sanctions hits always go to a human: \
decide Review and escalate.
- Never Reject on ambiguous findings alone. If the evidence does not \
resolve a finding, decide Review and escalate to a human.
- Cite evidence by its code. Only cite codes that appear in the \
evidence list. Every ambiguous finding you resolve must be cited.
- Use only these reason codes: %s.
- Reply with a single JSON object and nothing else, with keys \
"decision" (Approve or Review), "reason_codes" (list), "citations" \
(list of evidence codes), and "rationale" (one or two sentences).
""" % ", ".join(sorted(AGENT_REASON_CODES))


def build_prompt(case, scorer_result):
    """Build the user prompt from the label-free case view."""
    payload = {
        "company": case["company"],
        "directors": case["directors"],
        "dossier": case["dossier"],
        "rules_findings": scorer_result["reason_codes"],
        "evidence": scorer_result["evidence"],
    }
    return ("Resolve this ambiguous KYB case.\n\n"
            + json.dumps(payload, indent=2, sort_keys=True))


def decide(case, scorer_result, client):
    """Return the final decision record for one case.

    Non-ambiguous routes pass through unchanged with source "rules".
    Ambiguous cases call the model, validate, and either return the
    agent decision or a human-review fallback with source
    "agent_fallback".
    """
    if scorer_result["route"] != "ambiguous":
        return {
            "decision": scorer_result["decision"],
            "reason_codes": scorer_result["reason_codes"],
            "route": scorer_result["route"],
            "source": "rules",
            "citations": [item["code"]
                          for item in scorer_result["evidence"]],
            "rationale": None,
            "model": None,
            "input_tokens": None,
            "output_tokens": None,
            "latency_ms": None,
            "validation_errors": [],
        }

    response = client.complete(SYSTEM_PROMPT,
                               build_prompt(case, scorer_result))
    ok, parsed, errors = validate_agent_output(response["text"],
                                               scorer_result)
    base = {
        "model": response["model"],
        "input_tokens": response["input_tokens"],
        "output_tokens": response["output_tokens"],
        "latency_ms": response["latency_ms"],
        "raw_output": response["text"],
    }
    if not ok:
        return dict(base,
                    decision="Review",
                    reason_codes=["ESCALATE_TO_HUMAN"],
                    route="human_review",
                    source="agent_fallback",
                    citations=[],
                    rationale=None,
                    validation_errors=errors)
    route = "auto" if parsed["decision"] == "Approve" else "human_review"
    return dict(base,
                decision=parsed["decision"],
                reason_codes=parsed["reason_codes"],
                route=route,
                source="agent",
                citations=parsed["citations"],
                rationale=parsed["rationale"],
                validation_errors=[])
