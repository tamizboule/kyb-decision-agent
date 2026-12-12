# Demo script

A five minute walkthrough of the KYB decision agent. Everything runs
locally, data is synthetic, the only network call is the LLM agent on
ambiguous cases.

## Setup

```bash
git pull
python3 data/generate_cases.py
python3 src/storage/load_cases.py
python3 -m unittest discover -s tests -v
```

Say: 100 labelled synthetic cases, dev and holdout split, 32 tests.
The labels exist only to grade the system, decision code never reads
them, and a test proves it.

## Rules baseline

```bash
python3 evals/rules_baseline.py
```

Say: deterministic scorer with registry and sanctions mocks, cited
evidence per reason code. 99 of 100 correct, no false Approve, no
false Reject. 69 auto-decided, 12 document chase, 19 ambiguous. Point
at the single miss, a clean case whose director shares a name with a
sanctions entry. That false positive is the agent's job to triage,
not to auto-approve.

## Agent run

```bash
ANTHROPIC_API_KEY=... python3 evals/agent_eval.py
```

Say: only ambiguous cases reach the model. Structured JSON, cited
evidence, deterministic validator, fallback to human on anything
invalid. First live run scored 94 of 100 because the agent resolved
every name-only sanctions match as a false positive. The fix was a
policy guardrail in code, sanctions hits always go to a human, not a
better prompt. Second run 98 of 100, human queue 30 of 100 vs 31
rules-only, about 2.5 seconds and $0.007 per agent case.

Be honest about the read: on this dataset the agent barely shrinks
the queue, because policy keeps sanctions and borderline volume with
humans. Its value is triage quality, cited rationale, and the audit
trail. Queue reduction is a policy decision the eval can now measure.

## Human review queue

```bash
python3 src/pipeline.py
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run src/ui/app.py
```

Say: 30 cases waiting, 18 human review, 12 document chase. Open a
name-only sanctions case, show the agent rationale and the audit
history, record an override. The override appends to the audit log,
history is never rewritten, and the case leaves the queue.

## Close

Rules first, LLM for the ambiguous remainder, a human validates
anything risky, and every claim is measured on a labelled set with a
holdout split before it is believed.
