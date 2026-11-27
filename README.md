# kyb-decision-agent

A small KYB business onboarding decision agent, built as interview prep
for a Forward Deployed Engineering role. One agent decides a business
onboarding case, explains itself with cited sources, and routes anything
risky to a human.

## Problem

Onboarding a business customer is a regulated decision made from messy
inputs: company details, directors, documents, countries, activity, and
expected volumes. The agent has to check the facts, score what can be
scored deterministically, handle the ambiguous remainder, and never
decide silently on a risky case.

## Architecture

The stack is deliberately small. Dossier in, tools check the facts, a
risk scorer scores what it can deterministically, the agent handles the
ambiguous remainder and must cite a source for every fact it uses, a
validator checks the output shape, and the case lands in the review
queue with a full audit trail.

| Layer | Choice | What it proves |
| --- | --- | --- |
| Ingestion | JSON dossier loader in Python | Handling messy enterprise inputs |
| Tools | Company registry mock, sanctions list mock, risk scorer | Tool use, REST APIs, false positive handling |
| Decision agent | Rules first, then LLM for ambiguous cases, structured JSON output only | Agent design, no free text decisions |
| Storage | SQLite | Production SQL, batch pipeline, audit log |
| Review UI | Streamlit | Human in the loop review and override |
| Evals | Python script over the labelled 100 case set | Accuracy, precision, recall, cost and latency |

## Session 1: data and skeleton

Session 1 is done. It produced 100 labelled synthetic cases, the data
schema, the repo skeleton, and a SQLite store. No agent code and no eval
numbers exist yet. Those come in Sessions 2 and 3.

The dataset is 50 Approve, 30 Review, and 20 Reject, split 70 for
development and 30 held out. The generator is `data/generate_cases.py`,
standard library only, fixed seed, so the set is reproducible. The data
dictionary is `data/data_dictionary.md`. Edge cases are planted on
purpose: sanctions name-only near matches that are not the same person,
higher-risk countries with otherwise clean files, volumes that do not
match the activity or company age, missing or expired documents, a
dissolved or very recently created company asking for high volumes, and
inconsistent names or addresses between dossier and registry.

## How to run Session 1

From the repo root:

```bash
python3 data/generate_cases.py
python3 src/storage/load_cases.py
python3 -m unittest discover -s tests -v
```

The generator writes `data/cases.jsonl`, `data/cases_dev.jsonl`, and
`data/cases_holdout.jsonl`. The loader creates `data/kyb_cases.db` from
`src/storage/schema.sql` and loads all 100 cases. The database file is
not committed.

Prove the load with one SQL query:

```bash
sqlite3 data/kyb_cases.db \
  "SELECT ground_truth_label, COUNT(*) FROM cases GROUP BY ground_truth_label;"
```

## What is in the repo

| Path | Contents |
| --- | --- |
| `data/` | Generator, synthetic cases, data dictionary, holdout split |
| `src/agent/` | Decision agent, prompts, output schema and validator (Session 2) |
| `src/tools/` | Registry mock, sanctions mock, risk scorer (Session 2) |
| `src/storage/` | Database schema, loader, audit log queries |
| `src/ui/` | Review app code (Session 4) |
| `evals/` | Eval runner, scorecard output, error analysis notes (Session 3) |
| `demo/` | 2 minute demo script and recording link (Session 4) |
| `tests/` | Unit tests for the generator (Session 1) |

## Limits

This is a personal project. The data is synthetic, it is not production,
it is not connected to any employer system, and the volumes are small.
No eval numbers exist yet, and none are claimed here.
