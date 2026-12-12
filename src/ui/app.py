"""Streamlit review UI: the human validation queue.

Run from the repo root, after loading cases and running an eval so
the audit log has decisions to review:

    pip install -r requirements.txt
    python3 src/storage/load_cases.py
    python3 evals/rules_baseline.py
    ANTHROPIC_API_KEY=... python3 evals/agent_eval.py
    streamlit run src/ui/app.py

All queue logic lives in review.py and is unit-tested without
Streamlit. This file only renders and collects the human decision.
Overrides append to the audit log, history is never rewritten.
"""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from ui.review import (  # noqa: E402
    case_detail, human_queue, queue_summary, record_override)

st.set_page_config(page_title="KYB review queue", layout="wide")
st.title("KYB review queue")
st.caption(
    "Cases the rules and the agent would not auto-decide. "
    "Sanctions hits and document chase always land here.")

summary = queue_summary()
col1, col2, col3 = st.columns(3)
col1.metric("Waiting on a human", summary["total"])
col2.metric("Human review", summary["by_route"].get("human_review", 0))
col3.metric("Document chase",
            summary["by_route"].get("document_chase", 0))

queue = human_queue()
if not queue:
    st.success("Queue is empty. Every case has a final decision.")
    st.stop()

labels = ["%s  (%s, %s)" % (row["case_id"], row["route"],
                            ", ".join(row["reason_codes"]))
          for row in queue]
choice = st.selectbox("Case", labels)
selected = queue[labels.index(choice)]
detail = case_detail(selected["case_id"])
case = detail["case"]

left, right = st.columns(2)
with left:
    st.subheader(case["legal_name"])
    st.write({
        "registration_number": case["registration_number"],
        "country": case["country"],
        "incorporation_date": case["incorporation_date"],
        "status": case["status"],
        "activity_code": case["activity_code"],
        "expected_monthly_volume_eur": case["expected_monthly_volume"],
    })
    st.subheader("Directors")
    st.table(detail["directors"])
with right:
    st.subheader("Why it is here")
    st.write("Route: %s" % selected["route"])
    st.write("Decided by: %s" % selected["source"])
    st.write("Reason codes: %s" % ", ".join(selected["reason_codes"]))
    rationale = selected["detail"].get("rationale")
    if rationale:
        st.info(rationale)
    errors = selected["detail"].get("validation_errors")
    if errors:
        st.warning("Validator fallback: %s" % "; ".join(errors))
    st.subheader("Audit history")
    for row in detail["history"]:
        st.write("#%d %s, %s via %s, route %s" % (
            row["id"], row["stage"], row["decision"], row["source"],
            row["route"]))

st.subheader("Your decision")
decision = st.radio("Decision",
                    ["Approve", "Reject", "Request documents"],
                    horizontal=True)
note = st.text_input("Note for the audit log")
if st.button("Record decision"):
    record_override(selected["case_id"], decision, note)
    st.success("Recorded. %s is out of the queue." % selected["case_id"])
    st.rerun()
