"""Company registry mock.

Simulates an external company registry the agent can query. The mock is
seeded from the synthetic dataset to build the "world" (registry
records), but the decision code only ever sees lookup responses, never
labels or signals.

A lookup by registration number returns the registry record and a match
assessment against the legal name in the dossier:
- exact:    same registration number, same legal name
- partial:  same registration number, different legal name
- mismatch: registration number not found
"""

_SUFFIXES = ["Ltd", "SARL", "GmbH", "BV", "SAS", "Inc", "SA"]


def _variant_name(legal_name):
    """Deterministic legal-name variant, e.g. 'Atlas Labs Ltd' -> 'Atlas Labs SARL'."""
    parts = legal_name.rsplit(" ", 1)
    if len(parts) == 2 and parts[1] in _SUFFIXES:
        idx = _SUFFIXES.index(parts[1])
        return parts[0] + " " + _SUFFIXES[(idx + 1) % len(_SUFFIXES)]
    return legal_name + " (registry spelling)"


class CompanyRegistry:
    def __init__(self, records):
        # records: dict registration_number -> record dict
        self._records = records

    @classmethod
    def from_cases(cls, cases):
        """Build registry records from synthetic cases.

        For partial-match cases the registry holds a different legal name
        suffix, so the mismatch is discoverable through the lookup rather
        than read from the case signals.
        """
        records = {}
        for case in cases:
            company = case["company"]
            legal_name = company["legal_name"]
            if case["signals"]["registry_match"] == "partial":
                legal_name = _variant_name(legal_name)
            records[company["registration_number"]] = {
                "legal_name": legal_name,
                "registration_number": company["registration_number"],
                "country": company["country"],
                "incorporation_date": company["incorporation_date"],
                "status": company["status"],
            }
        return cls(records)

    def lookup(self, registration_number, legal_name):
        record = self._records.get(registration_number)
        if record is None:
            return {
                "found": False,
                "match": "mismatch",
                "record": None,
                "note": "Registration number not found in registry.",
            }
        if record["legal_name"] == legal_name:
            return {"found": True, "match": "exact", "record": record, "note": None}
        return {
            "found": True,
            "match": "partial",
            "record": record,
            "note": (
                "Registry record shows the same registration number but a "
                "different legal name: '%s' vs dossier '%s'."
                % (record["legal_name"], legal_name)
            ),
        }
