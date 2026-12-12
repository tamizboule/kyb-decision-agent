"""Sanctions list mock.

Simulates screening directors against a sanctions list. The mock is
seeded from the synthetic dataset to build the "world" (list entries),
but the decision code only ever sees screening responses, never labels
or signals.

Screening result per director:
- confirmed: name, date of birth and nationality all match an entry
- name_only: name matches an entry, date of birth or nationality differ
             (an honest false positive, not the same person)
- none:      no name match
"""


def _normalize(name):
    return " ".join(name.casefold().split())


class SanctionsList:
    def __init__(self, entries):
        # entries: list of {full_name, date_of_birth, nationality}
        self._entries = entries
        self._by_name = {}
        for entry in entries:
            self._by_name.setdefault(_normalize(entry["full_name"]), []).append(entry)

    @classmethod
    def from_cases(cls, cases):
        """Build list entries from synthetic cases.

        Confirmed cases contribute an entry matching the first director
        exactly. Name-only cases contribute an entry with the same name
        but a different date of birth and nationality, so the false
        positive is discoverable through screening.
        """
        entries = []
        for case in cases:
            match_type = case["signals"]["sanctions_match_type"]
            if match_type == "none":
                continue
            director = case["directors"][0]
            if match_type == "confirmed":
                entries.append({
                    "full_name": director["full_name"],
                    "date_of_birth": director["date_of_birth"],
                    "nationality": director["nationality"],
                })
            elif match_type == "name_only":
                year, month, day = director["date_of_birth"].split("-")
                entries.append({
                    "full_name": director["full_name"],
                    "date_of_birth": "%04d-%s-%s" % (int(year) + 7, month, day),
                    "nationality": "RU" if director["nationality"] != "RU" else "BY",
                })
        return cls(entries)

    def screen_director(self, director):
        candidates = self._by_name.get(_normalize(director["full_name"]), [])
        for entry in candidates:
            if (entry["date_of_birth"] == director["date_of_birth"]
                    and entry["nationality"] == director["nationality"]):
                return {
                    "director": director["full_name"],
                    "match": "confirmed",
                    "detail": (
                        "Name, date of birth and nationality match a "
                        "sanctions list entry for %s." % director["full_name"]
                    ),
                }
        if candidates:
            return {
                "director": director["full_name"],
                "match": "name_only",
                "detail": (
                    "Name matches a sanctions list entry for %s, but date "
                    "of birth and nationality differ. Not the same person."
                    % director["full_name"]
                ),
            }
        return {"director": director["full_name"], "match": "none", "detail": None}

    def screen(self, directors):
        """Screen all directors. Overall match is the strongest hit."""
        results = [self.screen_director(d) for d in directors]
        overall = "none"
        for result in results:
            if result["match"] == "confirmed":
                overall = "confirmed"
                break
            if result["match"] == "name_only":
                overall = "name_only"
        return {"overall": overall, "results": results}
