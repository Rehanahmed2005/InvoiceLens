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

Leave Gemini accuracy, time savings and delivery duration out until measured. For a manual sign-off, compare each exported file and order to the observations and decision, identify the reviewer and date, and record discrepancies in the blank audit sheet. Use the actual first working release and start timestamps for elapsed days. Git history alone cannot establish human review.
