"""Generate 100 synthetic labelled KYB onboarding cases.

Standard library only. Fixed seed (42) so the dataset is reproducible.
Clean cases are generated first, then mutated, one clear mutation per
edge case. Labels and reason codes are written at generation time, so the
generator always knows why a case has its label.

Usage:
    python3 data/generate_cases.py

Outputs (in the data/ directory):
    cases.jsonl           all 100 cases, one JSON object per line
    cases_dev.jsonl       70 development cases (35 Approve, 21 Review, 14 Reject)
    cases_holdout.jsonl   30 holdout cases (15 Approve, 9 Review, 6 Reject)

All data is synthetic. No real company, person, or employer data is used.
"""

import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
SPLIT_SEED = 7
DATA_DIR = Path(__file__).resolve().parent

ALL_DOCUMENTS = [
    "articles_of_incorporation",
    "proof_of_address",
    "director_id",
    "ubo_declaration",
    "bank_statement",
    "business_license",
]

LOW_RISK_COUNTRIES = ["FR", "DE", "GB", "NL", "IE", "US", "CA", "CH", "SE", "BE"]
# Synthetic demo classification only, not a real compliance list.
HIGH_RISK_COUNTRIES = ["NG", "PK", "UA", "TR", "BD"]

ACTIVITIES = {
    "SOFTWARE": 50000,
    "RETAIL_ECOMMERCE": 80000,
    "CONSULTING": 40000,
    "IMPORT_EXPORT": 150000,
    "LOGISTICS": 120000,
    "FOOD_SERVICES": 30000,
}
AMBIGUOUS_ACTIVITIES = ["GENERAL_TRADING", "OTHER_SERVICES"]
PROHIBITED_ACTIVITIES = ["GAMBLING", "ARMS_TRADING", "UNLICENSED_MONEY_TRANSFER"]

FIRST_NAMES = [
    "Amelie", "Lucas", "Chloe", "Hugo", "Emma", "Louis", "Camille", "Nathan",
    "Lea", "Jules", "Manon", "Antoine", "Sarah", "Thomas", "Ines", "Maxime",
    "Clara", "Paul", "Alice", "Raphael", "Juliette", "Gabriel", "Anna",
    "Martin", "Sofia", "David", "Elena", "Marc", "Nina", "Felix", "Laura",
    "Victor", "Maya", "Simon", "Eva", "Oscar", "Lena", "Noah", "Zoe",
]
LAST_NAMES = [
    "Martin", "Bernard", "Dubois", "Moreau", "Laurent", "Simon", "Michel",
    "Lefebvre", "Leroy", "Roux", "David", "Bertrand", "Morel", "Fournier",
    "Girard", "Bonnet", "Dupont", "Lambert", "Fontaine", "Rousseau",
    "Vincent", "Muller", "Faure", "Andre", "Mercier", "Blanc", "Guerin",
    "Boyer", "Garnier", "Chevalier", "Faure", "Roussel", "Petrov", "Kovacs",
    "Novak", "Silva", "Costa", "Rossi", "Weber", "Fischer",
]
COMPANY_WORDS_1 = [
    "North", "Blue", "Atlas", "Vertex", "Harbor", "Summit", "Cobalt",
    "Lumen", "Meridian", "Onyx", "Cedar", "Iron", "Silver", "Golden",
]
COMPANY_WORDS_2 = [
    "Logistics", "Software", "Trading", "Consulting", "Retail", "Foods",
    "Capital", "Labs", "Group", "Industries", "Partners", "Works",
]
COMPANY_SUFFIXES = ["Ltd", "SARL", "GmbH", "BV", "SAS", "Inc", "SA"]


def _random_date(rng, start, end):
    """Random date between start and end, inclusive, using rng."""
    span = (end - start).days
    return start + timedelta(days=rng.randint(0, span))


def _make_directors(rng, count):
    directors = []
    for i in range(count):
        directors.append({
            "full_name": rng.choice(FIRST_NAMES) + " " + rng.choice(LAST_NAMES),
            "date_of_birth": str(_random_date(
                rng, date(1970, 1, 1), date(1995, 12, 31))),
            "nationality": rng.choice(LOW_RISK_COUNTRIES),
            "role": "Director" if i == 0 else rng.choice(
                ["Director", "CEO", "Shareholder", "Secretary"]),
        })
    return directors


def _clean_case(rng, case_id, used_names):
    """Build one clean, approvable case. Mutation functions start from this."""
    created_at = _random_date(rng, date(2026, 11, 21), date(2026, 11, 27))
    while True:
        name = (rng.choice(COMPANY_WORDS_1) + " "
                + rng.choice(COMPANY_WORDS_2) + " "
                + rng.choice(COMPANY_SUFFIXES))
        if name not in used_names:
            used_names.add(name)
            break
    activity = rng.choice(list(ACTIVITIES))
    base_volume = ACTIVITIES[activity]
    country = rng.choice(LOW_RISK_COUNTRIES)
    expected_countries = [country]
    if rng.random() < 0.4:
        extra = rng.choice(LOW_RISK_COUNTRIES)
        if extra != country:
            expected_countries.append(extra)
    incorporation = created_at - timedelta(days=rng.randint(365, 15 * 365))
    return {
        "case_id": case_id,
        "created_at": str(created_at),
        "ground_truth_label": "Approve",
        "company": {
            "legal_name": name,
            "registration_number": "REG-" + str(10000000 + int(case_id[4:])),
            "country": country,
            "incorporation_date": str(incorporation),
            "status": "active",
            "activity_code": activity,
        },
        "directors": _make_directors(rng, rng.randint(1, 3)),
        "dossier": {
            "documents_present": list(ALL_DOCUMENTS),
            "documents_missing": [],
            "documents_expired": [],
            "expected_monthly_volume": round(
                base_volume * rng.uniform(0.5, 2.0) / 1000) * 1000,
            "expected_countries": expected_countries,
        },
        "signals": {
            "sanctions_match_type": "none",
            "sanctions_match_detail": None,
            "registry_match": "exact",
            "registry_note": None,
        },
        "expected_decision": "Approve",
        "expected_reason_codes": [
            "CLEAN_REGISTRY",
            "NO_SANCTIONS_MATCH",
            "COHERENT_VOLUME",
            "COMPLETE_DOCUMENTS",
        ],
    }


def _set_label(case, label, reason_codes):
    case["ground_truth_label"] = label
    case["expected_decision"] = label
    case["expected_reason_codes"] = reason_codes
    return case


# Review mutations: one clear mutation per case.

def _mutate_missing_documents(rng, case):
    missing = rng.sample(ALL_DOCUMENTS, rng.randint(1, 2))
    case["dossier"]["documents_present"] = [
        d for d in ALL_DOCUMENTS if d not in missing]
    case["dossier"]["documents_missing"] = missing
    return _set_label(case, "Review", ["MISSING_DOCUMENTS"])


def _mutate_expired_documents(rng, case):
    expired = rng.sample(ALL_DOCUMENTS, 1)
    case["dossier"]["documents_present"] = [
        d for d in ALL_DOCUMENTS if d not in expired]
    case["dossier"]["documents_expired"] = expired
    return _set_label(case, "Review", ["EXPIRED_DOCUMENT"])


def _mutate_name_only_sanctions(rng, case):
    director = case["directors"][0]
    case["signals"]["sanctions_match_type"] = "name_only"
    case["signals"]["sanctions_match_detail"] = (
        "Name matches a sanctions list entry for " + director["full_name"]
        + ", but date of birth and nationality differ. Not the same person.")
    return _set_label(case, "Review", ["NAME_ONLY_SANCTIONS_MATCH"])


def _mutate_high_risk_country(rng, case):
    country = rng.choice(HIGH_RISK_COUNTRIES)
    case["company"]["country"] = country
    case["dossier"]["expected_countries"] = [country]
    return _set_label(case, "Review", ["HIGH_RISK_COUNTRY"])


def _mutate_borderline_volume(rng, case):
    base = ACTIVITIES[case["company"]["activity_code"]]
    case["dossier"]["expected_monthly_volume"] = round(
        base * rng.uniform(2.5, 4.0) / 1000) * 1000
    return _set_label(case, "Review", ["BORDERLINE_VOLUME"])


def _mutate_ambiguous_activity(rng, case):
    case["company"]["activity_code"] = rng.choice(AMBIGUOUS_ACTIVITIES)
    return _set_label(case, "Review", ["AMBIGUOUS_ACTIVITY"])


def _mutate_registry_partial(rng, case):
    case["signals"]["registry_match"] = "partial"
    case["signals"]["registry_note"] = (
        "Registry record shows the same registration number but a different "
        "legal name suffix and a different registered address.")
    return _set_label(case, "Review", ["REGISTRY_MISMATCH"])


# Reject mutations: one clear mutation per case.

def _mutate_confirmed_sanctions(rng, case):
    director = case["directors"][0]
    case["signals"]["sanctions_match_type"] = "confirmed"
    case["signals"]["sanctions_match_detail"] = (
        "Name, date of birth and nationality match a sanctions list entry "
        "for " + director["full_name"] + ".")
    return _set_label(case, "Reject", ["CONFIRMED_SANCTIONS_MATCH"])


def _mutate_dissolved(rng, case):
    case["company"]["status"] = "dissolved"
    return _set_label(case, "Reject", ["DISSOLVED_COMPANY"])


def _mutate_incoherent_volume(rng, case, recent=False):
    base = ACTIVITIES[case["company"]["activity_code"]]
    case["dossier"]["expected_monthly_volume"] = round(
        base * rng.uniform(6.0, 12.0) / 1000) * 1000
    codes = ["INCOHERENT_VOLUME"]
    if recent:
        created = date.fromisoformat(case["created_at"])
        case["company"]["incorporation_date"] = str(
            created - timedelta(days=rng.randint(10, 60)))
        codes.append("RECENT_INCORPORATION_HIGH_VOLUME")
    return _set_label(case, "Reject", codes)


def _mutate_prohibited_activity(rng, case):
    case["company"]["activity_code"] = rng.choice(PROHIBITED_ACTIVITIES)
    return _set_label(case, "Reject", ["PROHIBITED_ACTIVITY"])


REVIEW_PLAN = [
    (_mutate_missing_documents, 8),
    (_mutate_expired_documents, 4),
    (_mutate_name_only_sanctions, 6),
    (_mutate_high_risk_country, 4),
    (_mutate_borderline_volume, 4),
    (_mutate_ambiguous_activity, 2),
    (_mutate_registry_partial, 2),
]

REJECT_PLAN = [
    (_mutate_confirmed_sanctions, 7),
    (_mutate_dissolved, 5),
    (_mutate_prohibited_activity, 4),
]


def generate():
    rng = random.Random(SEED)
    used_names = set()
    cases = []
    for i in range(1, 51):
        cases.append(_clean_case(rng, "KYB-%04d" % i, used_names))
    n = 51
    for mutate, count in REVIEW_PLAN:
        for _ in range(count):
            cases.append(mutate(rng, _clean_case(rng, "KYB-%04d" % n, used_names)))
            n += 1
    for mutate, count in REJECT_PLAN:
        for _ in range(count):
            cases.append(mutate(rng, _clean_case(rng, "KYB-%04d" % n, used_names)))
            n += 1
    # Incoherent volume rejects: 4 cases, 2 of them very recently created.
    for j in range(4):
        cases.append(_mutate_incoherent_volume(
            rng, _clean_case(rng, "KYB-%04d" % n, used_names),
            recent=(j < 2)))
        n += 1
    assert len(cases) == 100, len(cases)
    return cases


def _write_jsonl(path, cases):
    with open(path, "w", encoding="utf-8") as f:
        for case in cases:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")


def split(cases):
    """Stratified 70/30 split, same label proportions in both files."""
    rng = random.Random(SPLIT_SEED)
    dev, holdout = [], []
    for label, dev_n in [("Approve", 35), ("Review", 21), ("Reject", 14)]:
        group = [c for c in cases if c["ground_truth_label"] == label]
        rng.shuffle(group)
        dev.extend(group[:dev_n])
        holdout.extend(group[dev_n:])
    dev.sort(key=lambda c: c["case_id"])
    holdout.sort(key=lambda c: c["case_id"])
    return dev, holdout


def main():
    cases = generate()
    _write_jsonl(DATA_DIR / "cases.jsonl", cases)
    dev, holdout = split(cases)
    _write_jsonl(DATA_DIR / "cases_dev.jsonl", dev)
    _write_jsonl(DATA_DIR / "cases_holdout.jsonl", holdout)
    from collections import Counter
    print("cases.jsonl:", len(cases), dict(Counter(
        c["ground_truth_label"] for c in cases)))
    print("cases_dev.jsonl:", len(dev), dict(Counter(
        c["ground_truth_label"] for c in dev)))
    print("cases_holdout.jsonl:", len(holdout), dict(Counter(
        c["ground_truth_label"] for c in holdout)))


if __name__ == "__main__":
    main()
