# Demo narration

The recorded demo is demo/kyb-demo.mp4, about 2 minutes 49 seconds,
narrated in English. Scenes are rendered by demo/render_scenes.py
from the architecture diagram, the dataset chart, and real terminal
output. Narration text per scene:

1. Title. This is a KYB decision agent. Know your business
   onboarding, decided by rules first, with an LLM only for the
   ambiguous remainder, and a human validating anything risky. The
   data is synthetic, and every claim in this demo is measured on a
   labelled set.
2. Design and flow. A business dossier goes through fact checking
   tools, a company registry and a sanctions list, then a
   deterministic risk scorer. Clear cut cases are decided by rules.
   Ambiguous cases go to the LLM agent, whose output passes a
   validator before anything is decided. Everything lands in an
   audit log, and evals measure the whole pipeline.
3. Dataset. One hundred synthetic labelled cases, fifty Approve,
   thirty Review, twenty Reject, split into seventy dev and thirty
   holdout. Each edge case has one clear mutation. Labels exist only
   to grade the system.
4. Rules baseline. Ninety nine out of one hundred, no false Approve,
   no false Reject. Sixty nine auto decided, twelve document chase,
   nineteen ambiguous. The single miss is a clean case whose
   director shares a name with a sanctions entry.
5. Scorecard. First live agent run ninety four out of one hundred,
   over approving name only sanctions matches. Fix was policy in
   code, sanctions hits always go to a human. Second run ninety
   eight out of one hundred, no false Reject, about two and a half
   seconds of latency, under a cent per agent case.
6. Human review queue. Thirty one cases in rules only mode, each
   with why it is there, the agent rationale, and full audit
   history. Overrides append, history is never rewritten.
7. Close. Rules first. LLM for the ambiguous remainder. A human
   validates anything risky. Every claim measured before it is
   believed.
