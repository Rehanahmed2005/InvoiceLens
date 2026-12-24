# InvoiceLens handoff

**Scope of this handoff** — Documentation only. The next development goal is a genuinely agentic investigation of ambiguous invoices. No new agent behavior has been implemented.

**Baseline** — Private [Rehanahmed2005/InvoiceLens](https://github.com/Rehanahmed2005/InvoiceLens), branch `main`, application revision [a9601ba](https://github.com/Rehanahmed2005/InvoiceLens/commit/a9601baad2514cc457de1fab4b7d8c149cfef3fe). Local `main` and `origin/main` matched before this document. The working directory on the original Mac is `/Users/rehanAhmed/InvoiceLens`. Start there and check `git status -sb` before editing.

**The most important distinction** — The application automates a fixed workflow. The class named `Agent` coordinates it. Gemini optionally transcribes one document. Python rules determine whether it passes or needs review. A person can accept certain exceptions. The accounting API enforces the resulting approval. There is no model-directed investigation, tool selection or iterative reasoning loop today.

## Start here

| Area | Implemented | Evidence and limits |
|---|---|---|
| Local demo | PDF text, template scan recognition, sample orders, review and mock posting | **Verified in process** with SQLite, real synthetic document bytes and FastAPI requests. |
| Verification and recovery | Decimal calculations, per-line findings, review safeguards, two duplicate checks and receipt recovery | **Verified** by the automated suite and a separate ledger replay on SQLite. |
| Web interface | Responsive inbox, source preview, review dialogs, orders, accounting and evaluation | **Partly verified**. Production build passed. Chrome inspection used captured API responses. Live browser writes remain unverified. |
| PostgreSQL | Default launcher, psycopg adapter, schema and private local cluster setup | **Unverified at runtime**. No successful PostgreSQL startup or workflow run in this environment. |
| Gemini API | Explicit upload option, structured request, schema validation and error handling | **Mock-tested only**. No live response, model availability, cost eligibility or accuracy established. |
| Evaluation | Synthetic corpus, scoring, replay suite, audit export and study calculator | **Verified local benchmark**. Human review, usability sessions, time saved and delivery duration remain unmeasured. |
| Agentic investigation | Future work | **Unimplemented**. Keep the current deterministic path as a baseline. |

Read [README.md](README.md) for the demo, [docs/development.md](docs/development.md) for implementation notes, [docs/evaluation.md](docs/evaluation.md) for the protocol and [evaluation/results.json](evaluation/results.json) for individual outcomes. The [inbox screenshot](docs/inbox.png) is a visual reference.

## Original brief and constraints

- Build a small, distinctive software engineering portfolio project with Codex. Help someone checking supplier invoices find line-level discrepancies, verify amounts, escalate uncertainty and submit approved invoices to a **test** accounting system exactly once in the demonstrated scenarios.
- Keep Python, PostgreSQL, the Google Gemini API integration and Codex. Support real PDF and image input, believable synthetic samples, a quick demonstration, reproducible evaluation, a clean repository and simple setup. Keep the architecture proportionate to a personal project.
- **₹0 additional expenditure.** Use free resources, open-source tools and verified free API allowances. Never enable billing, buy credits or start a paid trial. A Google AI Plus subscription alone establishes nothing about API billing. Local mode requires no key. The user can supply a key through a local `.env` if needed.
- Keep work in the designated project workspace. The user authorized normal incremental commits and pushes to the existing private GitHub repository. Preserve actual authorship, timestamps and history. Avoid manufactured commits, history rewriting and force pushes. No public release, external deployment or other publication was authorized.
- Make routine engineering and design decisions independently. Ask only for genuinely missing credentials, permission or information. Test the app, inspect its appearance and document any gaps. Never invent benchmark numbers, people, time savings, manual checks or release dates.

## Running the app

Use macOS or Linux with Bash, Python 3.11–3.14, Node 22.13+ and npm. The default database also needs PostgreSQL 15+ with `initdb` and `pg_ctl` on `PATH`, or a dedicated empty database. Run commands from the repository root.

```sh
# Fastest local verification and demo, no key or database server needed
./start --lite --check
./start --lite
```

Open [http://127.0.0.1:8040](http://127.0.0.1:8040). Interactive API docs are at [/docs](http://127.0.0.1:8040/docs). Stop with Ctrl+C. Run one mode at a time on the default port.

```sh
# Primary PostgreSQL path, pending verification on a host that permits it
./start --check
./start
```

- [start](start) creates `.venv` via uv or Python venv, checks imports, installs requirements as needed, runs `npm ci` when needed and builds stale web assets. A clean install normally needs network access. Even a fresh lite install may install the full Python requirements.
- [lens/launch.py](lens/launch.py) runs Uvicorn on loopback. `--check` uses TestClient to check the built home page and minimum workspace counts, then exits. It still initializes and seeds the selected database. Use `./start --port 8042` to change the web port.
- PostgreSQL defaults to `.local/postgres`, user `invoicelens`, database `postgres`, private Unix socket, port number 55432, TCP listening disabled. The launcher stops a cluster it started. A configured `DATABASE_URL` bypasses cluster management. Use a dedicated database because startup creates tables and inserts demo records.
- `--lite` takes precedence over `DATABASE_URL` and uses `.local/demo.db`. Each database preserves decisions across restarts. Use a separate test database or fresh checkout for a pristine demo. Preserve existing decisions and audit files.
- For UI development, run `npm run dev` in a second terminal alongside the backend on port 8040. [vite.config.ts](vite.config.ts) proxies `/api` there.

### Dependencies and local state

[requirements.txt](requirements.txt) includes FastAPI, Pydantic 2, Uvicorn, HTTPX, psycopg 3 binary, python-multipart, python-dotenv, Pillow 12.3.0, pypdfium2 5.13.0 and ReportLab 4.4.9. The image and PDF dependencies are pinned for reproducibility. Several other Python dependencies use ranges.

[package.json](package.json) and [package-lock.json](package-lock.json) cover React and React DOM 19, TypeScript 5.9, Vite 7, Astryx core and CLI, StyleX, Lucide and Playwright Core. `.npmrc` enables legacy peer dependency resolution. The browser test expects locally installed Google Chrome.

The original Mac had a working Python 3.14.0 environment for lite mode, built assets and cached packages. The earlier browser attempt used Node 22.17.0. Check the active shell's versions. The restricted setup relied on local caches and existing Python packages, so a fresh network install remains untested. At handoff `psycopg` was missing from `.venv`. Keep `.env`, `.local/`, `.venv/`, `node_modules/`, `dist/`, tool caches and study records out of Git. The repository tracks a template at [.env.example](.env.example).

**Check local configuration before staging.** The committed rules ignore `.env` and track `.env.example`. During handoff the original workspace acquired three uncommitted changes. The example was deleted locally, `.gitignore` was modified and `.env` appeared as an **untracked file that Git would allow into a commit**. These changes were left untouched. The private key should be rotated before use because it was visible in editor inspection output. No key was included in the handoff.

Check `git status -sb` and `git check-ignore -q .env` again. The latter should exit zero. Preserve local edits, stage specific paths only and verify the staged filenames. Never stage or print `.env`. Read the original template with `git show HEAD:.env.example` if it is missing locally.

## Two-minute demo on fresh data

1. Startup validates [12 purchase orders](samples/orders.json) and runs the normal local ingestion path on ten [PDFs](samples/) from INV-1039 through INV-1048. Expect **six posted and four in review**. The additional two upload examples are deliberately unseeded.
2. Open **INV-1048** against **PO-4821**. Meridian Office charged ₹5,250 per chair for eight chairs ordered at ₹4,850, plus 12 cable trays against 10 ordered at ₹480. The excess is ₹4,160 before tax and **₹4,908.80 including 18% tax**. Toggle **Differences only** to reduce five lines to two and inspect **View original**.
3. Accept the simulated change with a reason using **Approve & post**, or reject it. Check **Activity** and the **Accounting** ledger. **INV-1046** has a blocking tax error. **INV-1042** has a supplier mismatch. **INV-1044** has a quantity exception.
4. Upload [INV-1037.png](samples/INV-1037.png) twice in local mode. A match posts once and the repeat opens the existing record. [INV-1038.pdf](samples/INV-1038.pdf) provides a fresh price exception.
5. Open **Evaluation** and download the report. This screen reads the committed report, independent of both the user's ledger and new runs in `.local/`.

## Architecture and decision path

A single Python process serves the built React app and the main FastAPI API. A second FastAPI application acts as the test accounting service over HTTPX's in-process ASGI transport. Both use the same database. There is no background worker, remote ledger or real payment.

```text
file → digest lookup → file inspection → selected reader → Invoice
     → normalize → look up PO → check → save original, observations and findings
                                      ├─ no findings → approved → send → posted
                                      └─ findings    → review   → reject, or eligible approval
reader failure → upload error           receipt failure → approved, retryable
```

### 1. Intake and purchase orders

[lens/app.py](lens/app.py) loads `.env`, wires `create_app`, registers API routes and mounts `dist/` when present. The lifespan loads orders and replays the seed PDFs. [lens/orders.py](lens/orders.py) validates unique normalized order numbers and SKUs, supplier, ISO dates, INR, tax rate, quantities and line arithmetic. To add test orders, follow the example JSON array in `samples/orders.json`, put new IDs in `.local/orders.json` and restart. Existing order IDs are immutable on insert.

[lens/agent.py](lens/agent.py) runs `Agent.read` in a thread pool from `Agent.ingest`. A SHA-256 digest of the bytes finds exact repeats before any reading. Re-uploading identical bytes with another reader still returns the existing ID. To compare readers use the evaluation harness or isolated databases.

[lens/extract.py](lens/extract.py) checks actual content. Limits are 8 MiB, one PNG or JPEG up to 20 million pixels, or a PDF of one to eight pages. PDFium access is serialized with a lock. The local reader accepts one page only. It uses a PDF text layer when available. Image-only PDFs and images go through deskewing, a fixed grid and comparison with reference Courier glyphs at several brightness thresholds. `parse` expects known field labels and table structure. This is template-specific OCR.

### 2. Exactly where Gemini enters

- `POST /api/invoices` accepts a multipart `file` and `mode`. The default is `local`. Selecting `gemini` invokes `lens.extract.gemini`. Startup seeding and built-in sample shortcuts always use local mode. There is no automatic escalation to Google.
- The server uses `GEMINI_API_KEY` and `GEMINI_MODEL`, defaulting in code to `gemini-3.1-flash-lite`. The UI availability flag tests for a key's presence only. The request sends the **whole file** as base64 inline data, a transcription prompt and a JSON schema via HTTPX to Google's `v1beta/models/{model}:generateContent` endpoint. The key travels in the `x-goog-api-key` header. Timeout is 45 seconds.
- The prompt asks for printed values in original row order, preservation of arithmetic errors and explicit uncertainty. The client requires a completed `STOP` response, validates Pydantic `Invoice` and `Line` objects and requires an explicit `uncertain` array. Fields are strings, with limits of 200 characters per field, 100 lines and 50 uncertainty entries.
- A valid response with uncertainty triggers a blocking finding. Invalid, incomplete or quota-failed responses and unreadable local files raise `DocumentError`, normally HTTP 422, before a new invoice is saved. These failures never populate the review queue. There is no automatic retry or alternate reader.
- Gemini sees neither PO data nor accounting tools. Its transcription **can influence the decision** through the values and uncertainty it returns. Schema validation cannot establish that the model copied everything faithfully. A plausible wrong transcription or omitted uncertainty can escape detection if the resulting values satisfy the rules.

### 3. What makes the decision

[lens/checks.py](lens/checks.py) defines the shared contracts and policy. `normalize` preserves a separate raw observation, cleans whitespace, converts supported ISO and day-first dates, handles rupee prefixes and Indian or Western digit grouping, and rejects invalid numeric representations. Comparison helpers canonicalize identifiers and supplier forms such as “Private Limited” and “Pvt Ltd”. `Store.order` looks up the normalized PO number. No model picks a likely match.

`check(doc, order)` checks identity, supplier, currency, date relative to order and uncertainty. It joins items by normalized SKU independently of row order, checks descriptions, quantities and prices, and detects incomplete, repeated, missing or unexpected items. It recomputes each quantity × price, sums printed amounts, checks tax on the printed subtotal at the order rate and checks subtotal + tax against the printed total. Calculations use `Decimal` with half-up rounding to paise.

Each finding carries `code`, `message`, `row` (zero-based printed line or null) and `blocked`. The server enforces the following transitions.

| Condition | Result | Who can act |
|---|---|---|
| New invoice with no findings | `approved`, then immediate submission | Python orchestrator |
| Only `price` or `qty` findings | `review` | Reviewer may approve and submit or reject |
| Any `blocked=true` finding, including uncertainty or bad arithmetic | `review` with approval prohibited | Reviewer may reject and obtain a corrected file |
| Receipt confirmed | `posted` | Repeat sends reuse the receipt |
| Receipt still unconfirmed | `approved` | Retry posting explicitly |
| Rejection | `rejected` | A corrected file with different bytes can reuse the business key |

Both human decisions require a reason of 3–500 characters with at least three after trimming. `Store.decide` checks the findings and conditionally updates only a current review. Conflicting or forbidden decisions return HTTP 409. There is no in-place transcription editor.

### 4. Storage, duplicates and recovery

[lens/store.py](lens/store.py) uses one connection per transaction and parameterized SQL for both adapters. [lens/schema.sql](lens/schema.sql) defines `orders`, `invoices` and `bills`. The invoice keeps original bytes, file metadata, reader, raw JSON, normalized JSON, findings, status, note and timestamps. The UI's activity view draws from this state. There is no separate history of model reasoning or tool calls.

- `invoices.digest` is unique even after rejection. A second key hashes the canonical supplier and invoice number, falling back to the file digest when identity is incomplete. A partial unique index permits one non-rejected invoice per business key. Different encodings can therefore converge on the same record.
- [lens/accounting.py](lens/accounting.py) accepts only approved or already posted records. `send` performs `GET /bills/{key}`, then `POST /bills` only on 404. The mock verifies the key against the stored invoice, takes amounts from the database and enforces uniqueness on business key and invoice ID.
- Ledger insertion and `mark_posted` are separate commits. A lost receipt can leave a bill present and the invoice approved. A retry looks up the existing receipt, checks its invoice ID and confirms the posting. Re-uploading the original only opens the existing invoice. Use **Retry posting** for recovery.

### 5. API and interface map

The public routes below are local to the app. The mock `/bills` routes belong to the internal ASGI application.

| Method and path | Purpose |
|---|---|
| `GET /api/workspace` | Orders, normalized invoices, findings, bills, samples, database label, Gemini availability and recorded evaluation summary |
| `POST /api/invoices` or `POST /api/samples/{name}` | Upload or process one of the two allowed examples |
| `GET /api/invoices/{id}/preview?page=1` | JPEG preview with `X-Page-Count` |
| `POST /api/invoices/{id}/decision` | JSON `action` of `approve` or `reject` plus `note` |
| `POST /api/invoices/{id}/send` | Retry an approved bill or reuse its receipt |
| `GET /api/report` | Download `evaluation/results.json` |

[src/main.tsx](src/main.tsx) owns navigation, URL query state, requests and dialogs. [src/pages/table-inbox.tsx](src/pages/table-inbox.tsx) handles filtering, details, differences and decisions. [src/pages/records.tsx](src/pages/records.tsx) covers upload, original, orders, ledger and evaluation. Shared types and controls live in [src/api.ts](src/api.ts) and [src/ui.tsx](src/ui.tsx). [src/desk.css](src/desk.css) covers responsive and print styling.

## Design intent and six requested skills

Preserve the work-first inbox, aligned amount columns, visible order comparison, restrained blue-violet actions, amber exceptions, green confirmations and accessible text for every visual cue. The mobile view switches between the list and detail. Keep the decision controls easy to reach.

The original session used the following installed skills. On the original machine their instructions live under `~/.codex/skills/<directory>/SKILL.md`. Check the active session's skill catalog if locations change.

| Skill | Directory | Contribution and limits |
|---|---|---|
| Astryx | `astryx` | Two-pane table inbox, layout primitives and controls. Its check flagged an optional theme dependency. |
| Hallmark | `hallmark` | Hierarchy, responsive states and static checks. Headless rendering was unavailable. Two warnings concerned the navigation underline and activity copy. |
| 21st.dev | `21st` | Local design checks flagged theme color literals. Catalog access required sign-in. No catalog components were imported. |
| Ponytail | `ponytail` | Kept the scope to one Python process, one web build and a small storage layer. |
| Unslop | `unslop` | Restrained color, typography, spacing and task-specific details. |
| Hairline | `hairline-create` and `hairline-adopt` | [src/pair.js](src/pair.js) animates the invoice and PO sheets using the unchanged [public/hairline.js](public/hairline.js) engine. Preserve attribution in the README. |

## Testing and evidence

### Reproduce the baseline

```sh
./start --lite --check
npm run build
.venv/bin/python -m unittest discover -v
.venv/bin/python -m evaluation.run
cmp evaluation/results.json .local/results.json
```

`npm run build` runs TypeScript checking and Vite. The build and lite smoke check passed in the original session. **All 22 automated tests passed again during this handoff.** The [tests](tests/) cover parsing, money, orders, scoring, study inputs, simulated Gemini responses, simultaneous uploads and decisions, duplicate sends, blocked approvals and recovery after a lost receipt. The build warned about a JavaScript chunk over 500 kB. A Starlette warning about TestClient and HTTPX was non-fatal. Recheck it on dependency upgrades.

The earlier full local rerun was byte-identical to the committed report. That equality was reconfirmed from the saved files during this handoff. The report records Python 3.14.0, Pillow 12.3.0, pypdfium2 5.13.0, PDFium 153.0.7999.0 and ReportLab 4.4.9. If `cmp` differs, inspect versions and individual cases before changing the baseline. Rendering can vary across platforms.

### What was measured

[evaluation/fixtures.py](evaluation/fixtures.py) generates synthetic orders, integer-paise ground truth and real files with varied formatting, line order and scan quality. Some deliberately incorrect prices and quantities have internally consistent arithmetic. [evaluation/run.py](evaluation/run.py) runs file inspection, reading, normalization and checking against each case's supplied order. The 96-case experiment evaluates those functions directly. It does not exercise database lookup or post those invoices.

| Local reader split | Documents | Fields correct | Accuracy | Planted mistakes caught | Unreadable | Clean controls held or unreadable |
|---|---:|---:|---:|---:|---:|---:|
| Development | 48 | 1,344 / 1,344 | 100% | 42 / 42 | 0 | 0 / 12 |
| Holdout | 48 | 1,150 / 1,344 | 85.57% | 34 / 42 | 7 | 2 / 12 |
| Combined | 96 | 2,494 / 2,688 | 92.78% | 76 / 84 | 7 | 2 / 24 |

- Each format contributes 32 documents. Text PDF scored 903/906 fields (99.67%), PNG 814/896 (90.85%) and JPEG 777/886 (87.70%). Development cases informed OCR tuning. The harder holdout still shares the same template family. General supplier accuracy and Gemini accuracy remain unknown.
- Scoring uses eight header or total fields and five fields per printed line. Missing and extra fields count against accuracy. An unreadable invoice scores zero fields. A detection requires the planted code and location. A generic hold earns no credit. The checker also runs on perfect data to derive expected locations. Its **84/84** result isolates the rules and shares checker logic with scoring. Independent human validation is still outstanding.
- Of 72 erroneous invoices, 66 produced review findings and six failed to read. **Zero would auto-approve** under the measured policy. Six unreadable erroneous scans contained seven missed mistakes. Case 85 was held for an unclear total but missed its tax error. Clean case 81 was unreadable and clean case 88 was held.
- The separate ledger experiment used temporary SQLite and actual in-process API requests. **30/30** distinct clean PDFs posted, **60/60** repeat uploads were recognized (identical and re-rendered), **60/60** repeated sends reused receipts and **zero duplicate bills** were observed. This evidence applies to the mock system.

The first three résumé goals can cite these results with their synthetic, local-reader and SQLite/mock qualifications. Keep the development and holdout distinction visible. [docs/evaluation.md](docs/evaluation.md) includes defensible wording.

### Checks still pending

1. **PostgreSQL and clean startup.** The sandbox blocked the driver download and PostgreSQL shared memory. On a suitable host run `./start --check`, then `./start`. Confirm the database label, initial counts, decisions, duplicate behavior and persistence after restart. The automated SQLite tests alone cannot establish PostgreSQL parity.
2. **Live browser.** The sandbox denied binding ports 8040 and 18040. Chrome inspection of the compiled UI with captured workspace responses covered desktop and 390 px layouts, the differences switch, preview and disabled approval without a note. API writes were tested separately with TestClient. Run `npm run test:browser` where loopback and Chrome are available. [scripts/browser.mjs](scripts/browser.mjs) uses a disposable SQLite database on port 18040 with Gemini disabled, exercises decisions and replay, checks mobile layout and writes `.local/inbox.png` and `.local/phone.png`. This still leaves a live PostgreSQL UI check to do.
3. **Gemini.** Confirm that the chosen API project has billing disabled and the selected model has enough [free quota](https://ai.google.dev/gemini-api/docs/pricing) before any request. If that cannot be established, keep the demo local. Create `.env` from `.env.example` only if absent, set the key locally, restart and use a new synthetic upload. Never print the key or commit it. For a separate smoke benchmark use `.venv/bin/python -m evaluation.run --gemini --limit 3 --export .local/model-audit`. This interleaves one file per format, stops on a read failure and writes attempted results to `.local/gemini.json`. Verify the attempted count. Three files cannot establish general accuracy.
4. **Human audit and delivery duration.** Run `.venv/bin/python -m evaluation.run --export .local/audit-new` with an empty or unused destination. Each case gets the rendered file and JSON with order, expected fields, observations and findings. Record real reviewer, date, checks and discrepancies in `audit.csv`. The existing local `.local/manual-audit/` contained 96 case records and **no signed rows**. Do not overwrite it. Only report elapsed days to the first working version with evidence of actual start and working milestone. Automated tests and commit dates cannot establish manual sign-off.
5. **Human timing.** [evaluation/study.csv](evaluation/study.csv) is blank. Follow the [paired protocol](docs/evaluation.md#human-observation-protocol) with consenting invoice handlers, counterbalance the two five-invoice packets and method order, and keep anonymized records in `.local/observations.csv`. Run `.venv/bin/python -m evaluation.study .local/observations.csv`. Report participants, median minutes per five invoices and correctness for each method. Record observed friction, changes and retests separately by revision. No speedup or participant count can be claimed yet.

## Known limits and next development phase

The app assumes one complete PO per invoice, INR, one tax rate and an Indian date convention. There is no cumulative check across multiple bills on one order, partial delivery allocation, discount handling, credit-note policy or multi-rate tax model. Supplier aliases and reused invoice numbers can defeat or over-trigger identity matching. Scan positions and text labels are brittle. Uncertainty is a list of warnings without calibrated confidence.

Keep the app on loopback with synthetic data. It has host and origin checks but no multi-user authentication. The database retains source documents and decisions without app-level encryption. Document text is untrusted. A prompt asking a model to ignore embedded instructions cannot guarantee compliance.

### Proposed agentic work, for a later authorized session

**Goal** — Give the agent a meaningful choice about what evidence to seek when a document is ambiguous. Preserve deterministic financial checks and explicit human authority. The following is a suggested direction, with no implementation in this revision.

1. Freeze the current baseline and close the environment verification gaps above where possible. Define an uncertain case and a measurable outcome before adding a loop.
2. Start with one bounded investigation, such as deciding whether to inspect the printed totals region, re-read a suspect line or ask a reviewer. Give the model typed, read-only actions. Record its chosen action, supporting evidence and stop reason. Keep printed observations separate from PO expectations so a discrepancy cannot be silently “corrected” to match the order.
3. Cap steps, time and API requests. Preserve explicit opt-in for every workflow that sends document data externally. Stop safely on disagreement, missing evidence, invalid output or quota exhaustion. Keep the offline demo reproducible. Decide explicitly how a failed read should be represented before changing the current 422 behavior.
4. Let the server validate observations and rerun the same arithmetic and policy. Keep approval, rejection and ledger writes outside the model's tool set. Preserve blocking findings, reviewer notes, idempotency and receipt recovery.
5. Compare a fixed workflow and the proposed agent on the same inputs, then use fresh unseen layouts and adversarial document instructions. Measure correctly localized errors, unsafe approvals, false holds, unreadable files, request counts, latency and unresolved cases. Include replay and failure tests. Report simulated and live model evidence separately. Preserve the original report and never tune against a set still described as unseen.

A useful demonstration would show an ambiguous field, the evidence the agent chose to inspect, the resulting check and exactly why the case remained with a human or could proceed. A rewritten explanation of an existing rule result would leave the decision process unchanged.
