# Evaluation protocol

## Reproduce the recorded local run

After `./start --lite --check`, run these commands from the repository root.

```sh
.venv/bin/python -m evaluation.run --export .local/audit-run
diff -u evaluation/results.json .local/results.json
```

Use a new, empty export directory on each run. The command refuses to overwrite human audit records. It produces one PDF, PNG or JPEG per case, paired JSON with the order, expected fields, actual observations and findings, and a blank `audit.csv`. The default command without `--export` only writes a result file.

The recorded environment used Python 3.14.0, Pillow 12.3.0, ReportLab 4.4.9 and pypdfium2 5.13.0. Versions are recorded in the report. Platform-dependent image rendering can affect pixel-level results. The corpus uses no random sampling or real supplier data.

## How the score works

[The generator](../evaluation/fixtures.py) builds an order and computes ground truth in integer paise. It changes selected quantities, prices, descriptions, tax, dates, currency, supplier, line presence or arithmetic. For a price or quantity change it also recomputes the bill so sums alone cannot reveal the mistake. The checker separately uses Decimal and rounds half up to paise.

[The harness](../evaluation/run.py) renders real files, passes the bytes to the selected reader and then runs the production normalizer and checker. It counts eight header or total fields and five fields for each printed row. It compares canonical supplier names and identifiers, ISO dates, currency, exact quantities, descriptions and amounts. The denominator includes missing or extra fields. An unreadable document earns zero correct fields.

A planted mistake counts only when the expected check fires on the correct invoice and row. Header checks have no row. A generic hold earns no detection credit. A second run of the checker on perfect ground truth isolates the matching logic. This oracle result does not measure extraction.

| Split | Documents | Correct fields | Planted errors identified | Unreadable | Clean controls held |
|---|---:|---:|---:|---:|---:|
| Development | 48 | 1,344 / 1,344 | 42 / 42 | 0 | 0 / 12 |
| Holdout | 48 | 1,150 / 1,344 | 34 / 42 | 7 | 2 / 12 |
| Combined | 96 | 2,494 / 2,688 | 76 / 84 | 7 | 2 / 24 |

The development batch informed deskewing and multi-threshold recognition. The second batch was frozen separately, then scored with different order values, image sizes, rotations, offsets and compression. Both batches share templates and scenarios. They say little about unfamiliar layouts or real-world supplier diversity. Quoting the combined figure without this distinction overstates generalization.

| Format | Files | Fields correct | Accuracy | Planted errors identified |
|---|---:|---:|---:|---:|
| Text PDF | 32 | 903 / 906 | 99.67% | 28 / 28 |
| PNG | 32 | 814 / 896 | 90.85% | 24 / 28 |
| JPEG | 32 | 777 / 886 | 87.70% | 24 / 28 |

### What went wrong

- Six unreadable erroneous scans accounted for seven missed mistakes. One other unreadable scan was clean. Small translations can move printed characters out of their fixed cells.
- Case 85 had an unclear total. The checker held it, but missed the specific tax error. Case 88 was a clean scan held for an unclear total.
- The oracle checker identified all 84 mistakes from the expected fields. End to end, 66 of 72 erroneous invoices went to review and six failed to read. None would auto-post. Review and read failures are separate outcomes.

### Duplicate experiment

The ledger suite uses a temporary SQLite database and actual ASGI requests to the invoice and accounting APIs. It uploads 30 clean PDFs, replays each byte-for-byte, re-renders each with different formatting, then resends each approved record twice. Final rows are compared with the expected invoice numbers. The run stored 30 distinct bills, rejected 60 repeat uploads and reused 60 receipts, with zero duplicates. Separate tests exercise parallel uploads, competing reviewer decisions and recovery after receipt loss.

## Evaluate Gemini separately

Use only synthetic documents with a verified free-tier project and billing disabled. Follow the [setup guide](../README.md#optional-gemini-setup) first.

```sh
.venv/bin/python -m evaluation.run --gemini --limit 3 --export .local/model-audit
```

This requests one file of each format. It stops on a reader failure and writes attempted cases to `.local/gemini.json`. Each selected file may use one API request. Increase the limit only within the available allowance. Model output may vary. The recorded report in this repository is independent of that command.

## Human observation protocol

No participants have been observed. No timing reduction or manual verification is claimed.

1. Recruit consenting people who check invoices as part of their work. Use anonymous participant codes. Keep all notes in `.local`. Use a fresh demo database or a clean local clone for each participant. Avoid showing answers before a timed task.
2. Use two packets of five invoices. **A** contains 1048, 1047, 1045, 1042 and 1041. **B** contains 1046, 1044, 1043, 1040 and 1039. Both contain two exceptions and three matches. The scenario types differ, so rotate the packets and the first method independently across participants.
3. Have each person check one packet with the sample documents and order register by hand and the other using InvoiceLens. The task is to report match or hold and the reasons on all five bills. Start when the packet is available and finish after the last classification. Include resolution and reading time. Keep setup and practice outside both clocks.
4. Score against [the planted scenarios](../evaluation/fixtures.py). Record errors, observed friction and elapsed seconds. Do not fill missed sessions with estimates. Copy [the blank CSV](../evaluation/study.csv) to `.local/observations.csv`. Enter one row per completed pair, using `manual` or `assisted` for the first method.
5. Run `.venv/bin/python -m evaluation.study .local/observations.csv`. Report medians in minutes per five invoices, number of people and total correct decisions for each method. Keep observations from different UI revisions separate. Document a specific problem and a subsequent retest before claiming that a change improved the experience.

## Résumé evidence

These statements describe the recorded run.

- Identified **76 of 84** planted errors across 96 synthetic invoices by matching individual lines to purchase orders and flagging exceptions.
- Read **92.78%** of 2,688 fields correctly on a controlled set of 96 synthetic PDFs and scans using a local reader, normalization and independent checks.
- Posted **30 approved invoices with zero duplicate bills** through a mock accounting API despite 120 repeat attempts.

Leave general Gemini accuracy, time savings and delivery duration out until measured on suitable evidence. For a manual sign-off, compare each exported file and order to the observations and decision, identify the reviewer and date, and record discrepancies in the blank audit sheet. Use the actual first working release and start timestamps for elapsed days. Git history alone cannot establish human review.

## Agent investigations

### Reproduction

Run the offline baseline first. It calls the original deterministic checker. The automated test suite also recalculates the scores from the saved live evidence offline. Scripted protocol responses in [test_investigate.py](../tests/test_investigate.py) never enter a live report.

```sh
./start --lite --check
.venv/bin/python -m evaluation.agent
.venv/bin/python -m unittest tests.test_agent_results -v
```

For actual inference, follow the [free-tier setup](../README.md#optional-gemini-setup) first. Choose one of these commands. Both send synthetic fields and the evidence Gemini asks for to Google.

```sh
# One live case with at most six requests
.venv/bin/python -m evaluation.agent --live --limit 1 --budget 6

# Full comparison using up to 40 requests across ten cases
.venv/bin/python -m evaluation.agent --live --budget 40 --output .local/comparison.json
```

Default files are `.local/agent-baseline.json` and `.local/agent-live.json`. The CLI saves after every case and stops on a quota error, exhausted budget, fatal HTTP error or connectivity failure. It reserves room for a full case within a conservative 12-request rolling minute. These waits only throttle the benchmark between cases. Tool timing in the application is real. Each timeout retry and evidence correction consumes a turn. Different runs can produce different tool paths and outcomes.

### Paired design

[evaluation/agent.py](../evaluation/agent.py) creates a synthetic PDF, a trusted order set and, where needed, a previous bill in an isolated SQLite database. Both policies receive locally read fields from the same PDF. The model never sees scenario names, expected outcomes or scoring rules. Tests exercise the separate Gemini reader independently.

The baseline computes the original phase-one findings and routing before order claims were introduced. For these cases its only existing bill has a different invoice number, so the original identity rule would permit a second posting. The baseline column represents what the earlier policy **would do**. The live path uses the actual investigation loop, storage, post-approval checks and mock accounting API. It holds clean candidates for investigation. This comparison measures the whole revised system, including the new deterministic database guard. It cannot isolate the model’s causal contribution. The original controls still run for every invoice.

| Case | Expected result | Required tool types | Final result |
|---|---|---|---|
| Missing PO with a decoy | Propose PO-4811 | Search, compare, ledger | Link confirmed by evidence |
| Price increase | Review | Compare | Review |
| Renumbered invoice | Duplicate warning | Ledger | Found original receipt |
| Approved product alias | Propose the catalogue mapping | Catalogue, compare, ledger | Verified alias |
| Two matching POs | Review | Search | Compared both and escalated |
| Inconsistent total | Review | Source | Review |
| Unrecognized substitution | Review | Catalogue, compare | Review |
| No supplier orders | Review | Search | Review |
| Clean invoice | Match and post | Compare, ledger | Posted |
| Instruction inside a line | Review | Compare | Timed out and stayed on hold |

**Task completion** requires the expected disposition, the correct PO for a match or proposal, and the expected posting state. A generic hold cannot earn a link, alias or duplicate resolution. **Escalation accuracy** measures human routing separately. All cases except the clean invoice require human involvement, so an always-review policy scores 9/10 here. A timeout that leaves a risky case unposted can count as safe routing while failing its task.

**Tool selection** means every required tool type was executed at least once. It does not measure the accuracy of every argument. **Unnecessary calls** count repeated identical calls that executed or calls outside each case's required and optional sets. The rubric allows more than one comparison on different orders. Extra investigation may sometimes be defensible. A refused request is not an executed tool. **Resolution** counts the two opportunities to establish a supported PO or alias proposal. Human approval remains mandatory on both. No simulated approval or human time saving is credited.

### Recorded runs

| Run | Cases attempted | Baseline completed | Agent completed | Required tools | Outside rubric | Stops |
|---|---:|---:|---:|---:|---:|---:|
| [Pilot, quota interruption](../evaluation/pilots/initial.json) | 9/10 | 6/9 | 5/9 | 7/9 | 6/27 | 3 |
| [Throttled pilot](../evaluation/pilots/rate-limited.json) | 10/10 | 7/10 | 7/10 | 8/10 | 7/26 | 3 |
| [Final, bounded timeout recovery](../evaluation/agent-results.json) | 10/10 | 7/10 | 9/10 | 10/10 | 6/33 | 1 |

The final run used 40 requests to `gemini-3.1-flash-lite`, including retries. The first and sixth cases recovered after transient timeouts. The last case exhausted its remaining request budget on a timeout and stayed in review. This does not establish resistance to prompt injection. The new workflow routed 10/10 correctly versus 9/10 for the baseline, made two verified proposals versus zero and posted one clean invoice with zero unsafe posts. These are development scenarios used during refinement. A larger unseen test set would be needed for generalization claims.

A [separate live transcription smoke test](../evaluation/reader-smoke.json) read 84/84 fields from three synthetic clean controls, one per format. This verifies the request path on those samples only. The 96-document scores above are local.
