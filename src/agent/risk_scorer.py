"""Deterministic risk scorer: the rules-first layer.

Scores a KYB case from the dossier plus tool responses (registry
lookup, sanctions screening). It never reads ground-truth labels,
expected decisions, or dataset signals. Every reason code carries an
evidence citation naming its source.

Decision precedence: Reject over Review over Approve.

Review cases split into two kinds:
- document chase: missing or expired documents. Only the customer can
  fix these, so they go to a human queue, not to the LLM agent.
- ambiguous: name-only sanctions match, borderline volume, higher-risk
  country, ambiguous activity, partial registry match. These are the
  cases the LLM agent may resolve in the next step, with citations.

Guardrails: a confirmed sanctions match is always Reject, a name-only
match is never auto-approved and never auto-rejected.
"""

from datetime import date

# Policy tables. Typical monthly volume in EUR per activity code.
TYPICAL_VOLUME = {
    "SOFTWARE": 50000,
    "RETAIL_ECOMMERCE": 80000,
    "CONSULTING": 40000,
    "IMPORT_EXPORT": 150000,
    "LOGISTICS": 120000,
    "FOOD_SERVICES": 30000,
}
AMBIGUOUS_ACTIVITIES = {"GENERAL_TRADING", "OTHER_SERVICES"}
PROHIBITED_ACTIVITIES = {"GAMBLING", "ARMS_TRADING", "UNLICENSED_MONEY_TRANSFER"}
# Synthetic demo classification only, not a real compliance list.
HIGH_RISK_COUNTRIES = {"NG", "PK", "UA", "TR", "BD"}

# Volume ratio bands vs typical volume for the activity.
COHERENT_MAX_RATIO = 2.0
BORDERLINE_MAX_RATIO = 4.5
RECENT_INCORPORATION_DAYS = 90

REJECT_CODES = {
    "CONFIRMED_SANCTIONS_MATCH",
    "DISSOLVED_COMPANY",
    "PROHIBITED_ACTIVITY",
    "INCOHERENT_VOLUME",
    "RECENT_INCORPORATION_HIGH_VOLUME",
}
DOCUMENT_CODES = {"MISSING_DOCUMENTS", "EXPIRED_DOCUMENT"}
AMBIGUOUS_CODES = {
    "NAME_ONLY_SANCTIONS_MATCH",
    "BORDERLINE_VOLUME",
    "HIGH_RISK_COUNTRY",
    "AMBIGUOUS_ACTIVITY",
    "REGISTRY_MISMATCH",
}


def _evidence(code, source, detail):
    return {"code": code, "source": source, "detail": detail}


def score_case(case, registry, sanctions):
    """Score one case. `case` must not need labels or signals.

    Returns {decision, reason_codes, evidence, route} where route is
    one of: auto (Approve or Reject decided by rules), document_chase,
    ambiguous (eligible for the LLM agent step).
    """
    company = case["company"]
    dossier = case["dossier"]
    evidence = []

    # Tool calls: registry lookup and sanctions screening.
    reg = registry.lookup(company["registration_number"], company["legal_name"])
    screening = sanctions.screen(case["directors"])

    # Sanctions.
    if screening["overall"] == "confirmed":
        hit = next(r for r in screening["results"] if r["match"] == "confirmed")
        evidence.append(_evidence(
            "CONFIRMED_SANCTIONS_MATCH", "sanctions_screening", hit["detail"]))
    elif screening["overall"] == "name_only":
        hit = next(r for r in screening["results"] if r["match"] == "name_only")
        evidence.append(_evidence(
            "NAME_ONLY_SANCTIONS_MATCH", "sanctions_screening", hit["detail"]))

    # Registry: match quality and company status come from the registry,
    # not from the dossier.
    if reg["match"] in ("partial", "mismatch"):
        evidence.append(_evidence("REGISTRY_MISMATCH", "company_registry", reg["note"]))
    if reg["found"] and reg["record"]["status"] == "dissolved":
        evidence.append(_evidence(
            "DISSOLVED_COMPANY", "company_registry",
            "Registry status for %s is dissolved." % company["legal_name"]))

    # Activity.
    activity = company["activity_code"]
    if activity in PROHIBITED_ACTIVITIES:
        evidence.append(_evidence(
            "PROHIBITED_ACTIVITY", "dossier.company.activity_code",
            "Stated activity %s is prohibited." % activity))
    elif activity in AMBIGUOUS_ACTIVITIES:
        evidence.append(_evidence(
            "AMBIGUOUS_ACTIVITY", "dossier.company.activity_code",
            "Stated activity %s is too vague to assess." % activity))

    # Country.
    if company["country"] in HIGH_RISK_COUNTRIES:
        evidence.append(_evidence(
            "HIGH_RISK_COUNTRY", "dossier.company.country",
            "Company based in higher-risk country %s." % company["country"]))

    # Documents.
    if dossier["documents_missing"]:
        evidence.append(_evidence(
            "MISSING_DOCUMENTS", "dossier.documents_missing",
            "Missing: %s." % ", ".join(dossier["documents_missing"])))
    if dossier["documents_expired"]:
        evidence.append(_evidence(
            "EXPIRED_DOCUMENT", "dossier.documents_expired",
            "Expired: %s." % ", ".join(dossier["documents_expired"])))

    # Volume coherence and company age.
    typical = TYPICAL_VOLUME.get(activity)
    if typical:
        ratio = dossier["expected_monthly_volume"] / typical
        if ratio > BORDERLINE_MAX_RATIO:
            evidence.append(_evidence(
                "INCOHERENT_VOLUME", "dossier.expected_monthly_volume",
                "Expected volume %d EUR is %.1fx the typical %d EUR for %s."
                % (dossier["expected_monthly_volume"], ratio, typical, activity)))
            age_days = (date.fromisoformat(case["created_at"])
                        - date.fromisoformat(company["incorporation_date"])).days
            if age_days <= RECENT_INCORPORATION_DAYS:
                evidence.append(_evidence(
                    "RECENT_INCORPORATION_HIGH_VOLUME",
                    "dossier.company.incorporation_date",
                    "Incorporated %d days before application, asking for "
                    "%.1fx typical volume." % (age_days, ratio)))
        elif ratio > COHERENT_MAX_RATIO:
            evidence.append(_evidence(
                "BORDERLINE_VOLUME", "dossier.expected_monthly_volume",
                "Expected volume %d EUR is %.1fx the typical %d EUR for %s."
                % (dossier["expected_monthly_volume"], ratio, typical, activity)))

    codes = [e["code"] for e in evidence]

    if any(c in REJECT_CODES for c in codes):
        return {"decision": "Reject", "reason_codes": codes,
                "evidence": evidence, "route": "auto"}
    if codes:
        route = ("document_chase" if any(c in DOCUMENT_CODES for c in codes)
                 else "ambiguous")
        return {"decision": "Review", "reason_codes": codes,
                "evidence": evidence, "route": route}

    clean = [
        _evidence("CLEAN_REGISTRY", "company_registry",
                  "Registry record matches exactly."),
        _evidence("NO_SANCTIONS_MATCH", "sanctions_screening",
                  "No sanctions match of any kind."),
        _evidence("COHERENT_VOLUME", "dossier.expected_monthly_volume",
                  "Expected volume fits the activity."),
        _evidence("COMPLETE_DOCUMENTS", "dossier.documents_present",
                  "All documents present and in date."),
    ]
    return {"decision": "Approve",
            "reason_codes": [e["code"] for e in clean],
            "evidence": clean, "route": "auto"}
