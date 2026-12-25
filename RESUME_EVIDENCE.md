# Evidence behind the three resume claims

The sample is entirely synthetic. Use the qualifiers in the bullets. No measured human time savings, external customers, adoption, independent human verification or production deployments are claimed.

## 1. Autonomous investigation

> Built a Gemini agent that resolved 4 of 20 synthetic invoice discrepancies without manual lookup, including 4 of 6 recoverable cases, by checking orders, receipts and billing history.

**Status** — Demonstrated on the follow-up cohort. It resolved 20% of all discrepancies and 66.67% of the recoverable subset. This is a limited result. An earlier version resolved 2/20. Across both versions the result is 6/40 (15%), including 6/12 repairable cases. Do not describe 66.67% as the rate across all discrepancies.

- [Runner](lens/investigate.py), [buyer tools and verification](lens/buyer.py), [three-way checks](lens/threeway.py), [Odoo reads](lens/odoo.py) and [persistent worker](lens/desk.py).
- [Generator](evaluation/cases.py), [labels](evaluation/labels.json), [protocol](evaluation/PROTOCOL.md), [harness](evaluation/desk.py), [first run](evaluation/desk-live.json) and [follow-up](evaluation/desk-confirm.json). The follow-up was registered after transient failures in the first cohort. Both use Gemini 3.1 Flash-Lite and real JSON-2 lookups. The evidence stored in Git is a recording.
- Each cohort contains 24 PDFs. Four are clean, six have recoverable mismatches and fourteen must stay with a person. Resolution requires a supported Gemini recommendation, the oracle's unique authority, valid citations and independent line verification. No escalation, aborted attempt, manual link or programming-only lookup counts. Follow-up rows 0, 4, 8 and 13 resolved a missing reference, item alias, supplier alias and split delivery with a missing reference. No incorrect repair was accepted in 4 attempts. No unsafe recommendation was accepted on 14 mandatory holds.
- The follow-up completed 18/24 tasks. A direct three-way check completed 16/24. Exhaustive rules completed 24/24. Ordinary programming is stronger on this controlled task. Repeated scenarios, correlated synthetic reference numbers, a layout-aware PDF reader, a small sample and provider instability limit generalization.

Use the configured free-tier key and an isolated `./erp` process. Run each command separately. A live rerun can produce a different score.

```sh
.venv/bin/python -m evaluation.verify
.venv/bin/python -m evaluation.desk --split held --live --output .local/first.json
.venv/bin/python -m evaluation.desk --split confirm --live --output .local/followup.json
```

## 2. Independent ERP integration

> Posted 16 pre-authorized synthetic vendor bills to Odoo Community with zero duplicates, recovering from all 12 fault and concurrency scenarios through idempotent API writes.

**Status** — Demonstrated with scripted authorization. The [review path](lens/desk.py) requires explicit approval, a current recommendation, a review note and a fresh ledger check. The integration harness uses pre-authorized fixtures directly with the [JSON-2 client](lens/odoo.py). The [ERP add-on](erp_addons/lens_guard/__init__.py) enforces unique identities inside Odoo. The application never initiates a payment.

- [Exercise](evaluation/journal.py), [per-bill attempts and proof](evaluation/journal-results.json), [direct journal readback](evaluation/odoo-journal.txt), [SQL tool](scripts/journal) and [browser approval](evaluation/browser-live.json).
- Count a success only when the vendor bill is posted, numbered, balanced, unpaid and matches the approved data. Distinct verified identities / authorized identities = 16/16. Excess copies = sum of max(0, bill count − 1) per identity = 0. The scenario includes a replay for every bill. Faulted recoveries = 12/12. Two each covered lost create confirmation, lost post confirmation, connection failure, transient API failure, interrupted submitter and concurrent creation. The other four were normal controls.
- The ERP is an independent local process. The lost responses occur after the actual Odoo method succeeds. The other transport failures were injected deliberately. The client and test vendor namespaces are isolated. No human participant, production accounting account, payout or network uptime guarantee is implied.

Start a new company with `./erp --fresh`. Then run in a second terminal.

```sh
.venv/bin/python -m evaluation.journal --output .local/posting.json
scripts/journal AP-427
```

## 3. Financial reliability

> Detected 120/120 planted discrepancies with 0/24 false positives across 144 labelled synthetic invoices using deterministic three-way matching and regression tests.

**Status** — Demonstrated in the controlled financial regression. This is 100% observed recall, 100% precision and a 0% observed false-positive rate on 24 clean controls. These figures belong to the deterministic checker. Follow-up Gemini recall was 15/20 and its clean false-positive rate was 1/4.

- [Reader](lens/extract.py), [decimal and normalization helpers](lens/checks.py), [matching](lens/threeway.py), [144 detailed scores](evaluation/desk-results.json), [tests](tests/test_batch.py) and [regression command](scripts/check).
- Six variants of 24 synthetic scenarios. Each case is labelled by construction before checking. Correct positive flags / planted cases = 120/120. Incorrect holds / clean controls = 0/24. The original printed-order check scored 90/120 and 12/24 respectively on identical PDFs. The newer exact-reference control detected all positives too. Exhaustive matching additionally diagnosed the expected cause in 120/120 and cleared 36/36 repairable cases. [Separate invalid approval attempts](evaluation/approval-results.json) resulted in 0/14 authorizations.
- Template variation is limited. Data is held out by identities and values, not completely novel business processes. The accounting input in this regression is a fixture. Do not apply these percentages to unknown documents, OCR accuracy, real invoice volumes or the Gemini agent.

```sh
npm test
.venv/bin/python -m evaluation.cases
.venv/bin/python -m evaluation.desk --split held --output .local/financial.json
cmp .local/financial.json evaluation/desk-results.json
.venv/bin/python -m evaluation.approval --output .local/review.json
```

## Boundaries

[The evaluation report](evaluation/REPORT.md) records failures, tool selection, denominators, latency, controls and exact reproduction steps. Earlier experiments remain separate. [Original field extraction](evaluation/results.json) measured 2,494/2,688 correct details on 96 generated documents using the local reader. [Original agent results](evaluation/agent-results.json) used a different ten-case workflow. Do not add those samples, the development pilot or browser demonstrations to the new benchmark. A real business timing study and human review of every result remain unverified.
