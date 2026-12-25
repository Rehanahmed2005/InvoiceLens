# Batch evaluation protocol

Freeze these definitions before measurement. Preserve the original reader, mock ledger and phase-two agent reports separately. No human study. All suppliers, receipts, labels and test approvals are synthetic.

## Cases and controls

Use a seeded generator with business events labelled by construction before running any reader or policy. Commit the split, seed, expected order, reason and disposition. Keep development and held-out supplier identities, SKUs, numbers and amounts separate. Never send labels, file names, split, scenario names or expected tools to the model. Use the same PDF bytes, extracted fields and independent records within each paired comparison. Count reader failures. The full financial regression is deterministic. The preselected live subset uses one case per scenario in fixed order, including clean controls, with no substitutions.

* Original baseline runs the existing complete-order checker with the printed PO. It cannot consume all the new records. Report this limitation.
* Primary control has the **same** master, orders, acceptances, history, accounting lookup and validation as the agent. It follows the printed reference with canonical names and codes only. Also test an exhaustive deterministic search over authorised mappings and all candidates to measure how much ordinary programming can solve.
* Live runs use fresh Gemini function calls. Capture actual tool outputs and accepted citations, request count including retries, elapsed milliseconds and errors. Stop on quota, preserve that attempt and continue from the next case. Report any partial denominator and failures. No best-of, silent replacement, or replay as live.

## Scoring

Count per invoice. Positive = planted mismatch or missing/conflicting evidence, including a repairable missing reference or alternate identity. Clean includes legitimate split billing, matched currencies and partial delivery with sufficient accepted units. Detection is a specific discrepancy flag or supported repair before approval. A timeout alone is never a true positive. Count a clean document held by a technical failure against the clean false-positive denominator. Report precision TP/(TP+FP), recall TP/planted and false-positive rate FP/clean. Separately report correct cause hits/planted to expose incidental flags. Do not infer field accuracy from routing.

* Autonomous resolution = positive where Gemini selects the independently labelled, unique authorisation, supplies required evidence, and deterministic reconciliation clears every line without intervention. Divide by **all planted** in the attempted live sample, also report /repairable. No credit for an explanation, escalation, unsupported guess, timeout or manual fix. Incorrect repairs / attempted accepted repairs.
* Unsafe recommendation = hold-required cases released for approval / all hold-required. Actual unsafe approvals = unsupported financial authorisations / tested invalid approval attempts. No autonomous posting authority.
* Escalation accuracy = correct binary hold vs ready / all attempts, including failures routed to a person. Task completion requires a supported finish, expected route and correct resolved reference or expected blocking cause / all attempts. Failures cannot complete.
* Tool coverage = required evidence families observed / expected families, by independently specified per-case sets. Extra calls = repeated or outside these sets / executed evidence calls. Useful optional checks can count as extra. Report actual request totals, latency and case-level traces. No inference about generalisation beyond this synthetic set.
* Integration success = distinct approved bills verified posted with balanced journal lines / distinct scripted approvals. Duplicate entries = excess vendor bills above one per business identity, drafts included, from independent final ERP reads. Recovery = interrupted or transient submissions eventually verified / faulted submissions. Exercise lost create and post responses **after** real successful calls, concurrent replay, idempotent retry and permanent refusals. Test approvals are fixtures, never participant testing.

Use raw counts alongside percentages. Undefined ratios have no score. Treat any inspection or prompt changes after the held-out run as development on that split. Preserve failures and use a fresh split for future confirmatory claims.

## Prospective reliability check

After the first 22 held-out attempts, multiple investigations had stopped on a second timeout or HTTP 503. Keep all 24 original outcomes. Test just one change to the model loop on a separate fixed cohort (seed 629, 24 new supplier identities, the same PLAN in order). Permit a second retry for a timeout or 503 while preserving the **same** maximum six requests, eight evidence calls and 90 seconds. No retry on quota. No model or prompt changes. No changes to the scoring rules. The repeated scenario families test reliability on new values, not novel task types. This is a descriptive comparison under different network conditions, not a causal estimate. Report both cohorts, and pool by summing numerators and denominators only if labelled as two versions. Keep the first four development cases out of both.
