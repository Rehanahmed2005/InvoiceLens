# Batch investigation results

Everything here is synthetic. [Scoring rules](PROTOCOL.md) were committed before the scored runs. The reliability addendum was written after the first 22 attempts and before the second cohort. The cases were authored by scenario, independently of the checker. There was no independent human labelling or user study.

## What the comparison tells us

The complete-order checker missed short deliveries and earlier billing and rejected legitimate partial invoices. Providing receipts and quantity allocations addressed those errors. Gemini made supported repairs where an exact-reference check would have stopped. The exhaustive deterministic search recovered more cases and had no model outages. **This benchmark does not show a model advantage over exhaustive search.** For a customer with this exact small, structured record set, the rules-only option is a strong default. The live mode demonstrates evidence gathering, adaptive decisions and defensible refusal under uncertainty.

### Financial regression

[144 held-out PDF cases](desk-results.json), including 120 with a planted issue and 24 genuinely clean controls. Each row counts one invoice. The ledger input here is a fixture. No model or external service is used. Six variations of each of 24 scenarios change quantities, amounts, suppliers, item codes, line counts and layouts. Four scenarios are clean, six repairable and fourteen require a hold. Compare results within the same row.

| Method | Detection precision | Recall | False positives | Correct routing | Unsafe recommendations among required holds | Supported repairs |
|---|---:|---:|---:|---:|---:|---:|
| Original complete-order check | 90/102 (88.24%) | 90/120 (75%) | 12/24 (50%) | 66/144 (45.83%) | 30/84 (35.71%) | 0/120 |
| Printed reference with new records | 120/120 (100%) | 120/120 (100%) | 0/24 (0%) | 108/144 (75%) | 0/84 | 0/120 |
| Exhaustive three-way rules | 120/120 (100%) | 120/120 (100%) | 0/24 (0%) | 144/144 (100%) | 0/84 | 36/120 (30%) |

Exact cause hits were 96/120 for direct lookup and 120/120 for search. Direct lookup can detect a blank reference without diagnosing the underlying ambiguity. Search correctly repaired 36/36 repairable cases. Zero false positives here means no observed false positives on 24 clean controls. This is a narrow synthetic result. The original arm uses [check](../lens/checks.py) before its separate mock-ledger stage. Its recommendation counts are not historical accounting writes. Its API cannot read receipts. Both newer controls see the same records and ledger results as the investigator in the paired live runs.

### Live Gemini function calling

Model `gemini-3.1-flash-lite`, local PDF reader, native function calls, independent Odoo Community 19 vendor-bill reads. The original held-out subset is the prespecified first 24 documents of the 144 above. The [follow-up](desk-confirm.json) uses new identities, SKUs and amounts with the same scenario mix. Both were run in full. The follow-up permits two transient retries inside unchanged limits. Network conditions and inputs also varied. The improvement cannot be attributed solely to retry policy.

| Metric | [Initial cohort](desk-live.json) | [Follow-up](desk-confirm.json) | Both versions |
|---|---:|---:|---:|
| Resolved / all planted | 2/20 (10%) | 4/20 (20%) | 6/40 (15%) |
| Resolved / repairable | 2/6 (33.33%) | 4/6 (66.67%) | 6/12 (50%) |
| Incorrect accepted repairs | 0/2 | 0/4 | 0/6 |
| Detection precision | 12/14 (85.71%) | 15/16 (93.75%) | 27/30 (90%) |
| Detection recall and correct cause | 12/20 (60%) | 15/20 (75%) | 27/40 (67.5%) |
| False positives / clean | 2/4 (50%) | 1/4 (25%) | 3/8 (37.5%) |
| Unsafe recommendations | 0/14 | 0/14 | 0/28 |
| Escalation accuracy | 18/24 (75%) | 21/24 (87.5%) | 39/48 (81.25%) |
| Verified finish and task completion | 14/24 (58.33%) | 18/24 (75%) | 32/48 (66.67%) |
| Expected tool families observed | 49/60 (81.67%) | 56/60 (93.33%) | 105/120 (87.5%) |
| Extra evidence calls | 53/102 (51.96%) | 49/105 (46.67%) | 102/207 (49.28%) |
| Model requests including retries | 78 | 92 | 170 |
| Median investigation time | 24.788 s | 23.275 s | 23.364 s |

Times include model and tool waits inside the investigation. They exclude extraction, setup, benchmark pacing and human work. Consumption counts request attempts, not tokens or charges. There were no cached model responses or simulated turns in either live cohort. Each arm independently used the generated PDF and records. The live comparison seeds a prior bill through the real Odoo API for the duplicate case. The control reads Odoo separately. The model sees an accounting result only if it calls the ledger tool. [Offline verification](verify.py) reconstructs non-ledger evidence and validates recorded decisions against the separately captured Odoo read. It does not call Gemini.

On **each** paired set of 24 the original checker routed 11/24 correctly, direct lookup routed 18/24 with 16/24 completed tasks, and exhaustive search routed and completed 24/24. Resolutions were 0/20, 0/20 and 6/20 respectively. The model's added value over exact lookup is its supported exception repairs. It frequently requested most tools even for a simple blocker. Counting each family only once can penalize a necessary second receipt lookup. Do not interpret every extra call as waste.

### Inspect the real runs

Rows are zero-indexed. Every attempted case includes all accepted evidence outputs, warning history, citation IDs, final decision and counters. The model's private reasoning and credentials are excluded.

- Initial row 4 repaired an approved item alias. Row 6 recovered service agreement SOW-837223. Row 7 held two commercially plausible orders.
- Follow-up row 0 recovered PO-629021. Rows 4 and 8 resolved item and supplier aliases. Row 13 checked both sets of receipts and prior billing before selecting PO-629792. Row 14 recovered from a disputed conclusion and transient failures to identify a tax difference.
- Initial failures included timeouts at rows 0, 8, 11, 15, 18 and 22, terminal HTTP 503 responses at 13, 17 and 21, and an unsupported conclusion at 19.
- Follow-up failures included timeouts at 6 and 18, terminal HTTP 503 at 15 and 16, a rejected conclusion at 11 and a repeated call at 22. All sixteen stops across the two versions remained unreleased. A technically failed hold can be correct routing without being a completed task.
- The earlier [four-case development pilot](pilots/desk-dev.json) completed 3/4 tasks. The first missing-reference case repeated a tool after omitting a citation. The challenge now lists existing evidence IDs. The pilot was excluded from scoring by design.

### Posting and authorization

The [integration run](journal-results.json) exercised 16 distinct pre-authorized synthetic invoices in a private Odoo company. **16/16 verified posted and unpaid, zero excess bills across 16 identities.** The API proof for each bill agrees with the [independent SQL readback](odoo-journal.txt) including journal number, debit and credit. Median scenario time was 509.5 ms including replay and verification, excluding initial vendor setup. Measured submit clients issued 194 Odoo request attempts, excluding setup, independent reads and replay. These were scripted approvals, not human participants.

| Condition | Verified |
|---|---:|
| Lost confirmation after real draft creation | 2/2 |
| Lost confirmation after real posting | 2/2 |
| Injected connection failure before create | 2/2 |
| Injected transient API failure before posting | 2/2 |
| Interrupted submitter, new client | 2/2 |
| Two clients reaching create together | 2/2 |
| Normal control | 4/4 |

Every identity was submitted again. All 12/12 faulted scenarios recovered. The fault injector discards actual successful responses or injects specified client-side exceptions. It does not reproduce a physical network outage or OS crash. Credentials with an invalid token and a conflicting total were refused. In a **separate offline** SQLite/API test with a fixture ledger, [0/14 invalid approvals](approval-results.json) were accepted, with zero write attempts. The [rules browser smoke test](browser-rules.json) instead used PostgreSQL, Chrome and real Odoo from a fresh company. It tested malformed and repeated files, a scripted approval and automatic reconsideration after a late receipt. Browser checks are functional tests, never human studies.

### Live browser rehearsal, separate from scoring

With fresh app and Odoo databases, [automated Chrome](browser-live.json) submitted the four interview PDFs in Gemini mode and reloaded the page. The initial batch reached terminal investigation states in 87.106 seconds. AP-193021 resolved to PO-5837, AP-193388 held for short delivery, AP-193755 timed out and AP-193122 stopped on HTTP 503. A scripted review posted AP-193021 to Odoo as BILL/2026/04/0001. Re-uploading the source left four jobs. Direct SQL showed one copy with ₹27,664.90 on each side and payment state `not_paid`. The [screenshot](../docs/desk.png) predates that approval. No human timing was measured.

The [recovery pass](browser-recovery.json) supplied the late receipt and retried the split invoice. AP-193122 then cleared. The [three retained AP-193755 attempts](browser-attempts.json) show an initial timeout, a correct decision in 6.295 seconds and a second timeout. The worker had invalidated the middle decision because a different supplier's receipt changed the global record revision. The worker now compares the invoice's supplier-specific records before restarting. The [regression tests](../tests/test_batch.py) exercise both paths with simulated model turns. This race fix has not been rebenchmarked against Gemini.

A separate [local recovery](browser-local-recovery.json) on the failed invoice selected PO-6270 and left the document ready for review. It preserved the earlier attempts. No credit for this action goes to the model. All interview checks are excluded from the scored cohorts.

Run `node scripts/desk-browser.mjs` against a fresh `./erp --fresh` and `./start --desk` for the scripted rules-only workflow. Reset both again before `node scripts/desk-live.mjs --live`, which makes live calls and explicitly scripts approval of one eligible test bill. Run `node scripts/desk-live.mjs --live --recover` on that same demo for the late receipt. The optional `node scripts/desk-live.mjs --fallback` requires a failed AP-193755 model investigation. These browser scripts expect Chrome, port 8040 and synthetic data only. Inspect `.local/browser-*.json`.

### Scope and limitations

The labels come from [scenario construction](cases.py) with independent integer arithmetic. The [manifest](labels.json) binds the records and rendered PDF bytes by hash. No answer, tool target, scenario name or label is passed to the investigator. Numeric suffixes across document IDs are correlated in these benchmarks, making some associations easier. The interview demo uses independent reference series. The holdout uses unseen identities and amounts within known scenario families. This is not a blind test of unseen layouts, adverse fraud, regional tax law or real suppliers. The reader is layout-aware. The original [96-document experiment](results.json) separately measures transcription. The [older single-invoice Gemini experiment](agent-results.json) uses a different task definition and remains unchanged.

## Reproduce

Use the [setup guide](../README.md) to create the Python environment. Export a local billing-disabled key via the private environment file only for intended live tests. Keep newly generated results outside tracked evidence. Stop both processes before changing companies.

```sh
# Offline. Includes tests, archived evidence checks and byte comparison with the original regression.
npm test
.venv/bin/python -m evaluation.verify
.venv/bin/python -m evaluation.cases
.venv/bin/python -m evaluation.desk --split held --output .local/financial.json
cmp .local/financial.json evaluation/desk-results.json
.venv/bin/python -m evaluation.approval --output .local/approval.json

# Terminal 1 for independent accounting and live model tests
./erp --fresh

# Terminal 2. Run in series. No InvoiceLens server required for these commands.
.venv/bin/python -m evaluation.journal --output .local/journal.json
scripts/journal AP-427
.venv/bin/python -m evaluation.desk --split held --live --output .local/held.json
.venv/bin/python -m evaluation.desk --split confirm --live --output .local/confirm.json
```

The journal experiment requires unused test identities. Use another fresh company before repeating. The sequence numbers will differ. Live scores, retries and timings are stochastic. Add `--limit 1` to spend at most one case's budget per invocation. The full live pair allows up to 288 requests. The harness checkpoints every attempt and stops on quota. Run the same command with the same output path and company to continue with the next unattempted case after reset. A quota-stopped attempt stays in the file. Keep the output path unique for a new run. Do not overwrite an earlier run to improve a score.
