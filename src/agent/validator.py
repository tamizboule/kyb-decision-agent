"""Validator for LLM agent output.

The agent may only resolve ambiguous findings, and only with cited
evidence. Anything invalid, uncited, or outside the guardrails falls
back to human review. The validator is deterministic code, not a
second model call.

Guardrails:
- Decision must be Approve, Review, or Reject.
- Reason codes must come from the allowed agent vocabulary.
- Every citation must reference an evidence code the scorer produced
  for this case. Invented citations are rejected.
- Approve requires citations covering every ambiguous finding.
- Reject is not allowed on ambiguous findings alone (a name-only
  sanctions match or borderline volume is never, by itself, a Reject).
  The agent must escalate to Review instead.
- Approve is not allowed when a name-only sanctions match is among
  the findings. Sanctions hits always go to a human, however clear
  the false positive looks. First live eval (2026-12-12) showed the
  agent resolving every name-only case as a false positive, including
  cases labelled Review, so this is enforced in code, not just in the
  prompt.
"""

import json

from agent.risk_scorer import AMBIGUOUS_CODES

AGENT_REASON_CODES = {
    "NAME_ONLY_RESOLVED_FALSE_POSITIVE",
    "VOLUME_EXPLAINED_BY_ACTIVITY",
    "COUNTRY_RISK_ACCEPTABLE",
    "ACTIVITY_CLARIFIED",
    "REGISTRY_VARIANT_EXPLAINED",
    "INSUFFICIENT_EVIDENCE",
    "ESCALATE_TO_HUMAN",
}

DECISIONS = {"Approve", "Review", "Reject"}


def _parse(raw_text):
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = [line for line in lines
                 if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    return json.loads(text)


def validate_agent_output(raw_text, scorer_result):
    """Return (ok, parsed_or_none, errors)."""
    errors = []
    try:
        parsed = _parse(raw_text)
    except (json.JSONDecodeError, AttributeError) as exc:
        return False, None, ["output is not valid JSON: %s" % exc]

    if not isinstance(parsed, dict):
        return False, None, ["output is not a JSON object"]

    decision = parsed.get("decision")
    if decision not in DECISIONS:
        errors.append("decision %r is not one of %s"
                      % (decision, sorted(DECISIONS)))

    reason_codes = parsed.get("reason_codes")
    if not isinstance(reason_codes, list) or not reason_codes:
        errors.append("reason_codes must be a non-empty list")
        reason_codes = []
    unknown = [code for code in reason_codes
               if code not in AGENT_REASON_CODES]
    if unknown:
        errors.append("unknown reason codes: %s" % unknown)

    citations = parsed.get("citations")
    if not isinstance(citations, list):
        errors.append("citations must be a list")
        citations = []
    evidence_codes = {item["code"] for item in scorer_result["evidence"]}
    invented = [code for code in citations if code not in evidence_codes]
    if invented:
        errors.append("citations not in scorer evidence: %s" % invented)

    findings = [code for code in scorer_result["reason_codes"]
                if code in AMBIGUOUS_CODES]
    if decision == "Approve":
        uncovered = [code for code in findings if code not in citations]
        if uncovered:
            errors.append(
                "Approve without citations covering findings: %s"
                % uncovered)
    if decision == "Reject" and findings:
        errors.append(
            "Reject on ambiguous findings alone is not allowed, "
            "escalate to Review: %s" % findings)
    if decision == "Approve" and "NAME_ONLY_SANCTIONS_MATCH" in findings:
        errors.append(
            "Approve with a name-only sanctions match is not allowed, "
            "sanctions hits always go to a human")

    rationale = parsed.get("rationale")
    if not isinstance(rationale, str) or not rationale.strip():
        errors.append("rationale must be a non-empty string")

    if errors:
        return False, None, errors
    return True, parsed, []
