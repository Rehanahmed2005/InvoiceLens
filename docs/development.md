# Development guide

## Decisions and boundaries

The project has one Python process and one web build. Gemini has two independent roles. A reader can transcribe a file and an investigator can choose evidence tools for an invoice in review. Each requires an explicit request. The default local workflow makes no network calls to Google.

| Concern | Implementation |
|---|---|
| Input | [extract.py](../lens/extract.py) checks file signatures, decoded image size, PDF page count and an 8 MB limit. Images are PNG or JPEG. The local reader supports one page. Gemini accepts up to eight in this app. |
| Normalization | [checks.py](../lens/checks.py) parses Indian day-first dates and ISO dates, common supplier abbreviations and grouped amounts. It rejects ambiguous or negative money. Credits and non-INR bills need a different policy. |
| Routing | [agent.py](../lens/agent.py) coordinates transcribing, matching, review and submission. Both readers share the same checks. |
| Investigation | [investigate.py](../lens/investigate.py) implements the Gemini conversation. [evidence.py](../lens/evidence.py) restricts tools and verifies citations. [investigation.tsx](../src/investigation.tsx) consumes live events. |
| Storage | [schema.sql](../lens/schema.sql) and [store.py](../lens/store.py) use bound parameters and one connection per transaction. The original bytes, raw transcription, normalized invoice and findings stay together. |
| Accounting | [accounting.py](../lens/accounting.py) implements HTTP lookup and creation in an independently addressable ASGI application. It shares the store so it can verify approval. No separate service or credentials are needed. |
| Interface | [main.tsx](../src/main.tsx) owns URL state and requests. [The inbox](../src/pages/table-inbox.tsx) shows the comparison. [Records](../src/pages/records.tsx) contains the order, ledger, upload, source and evaluation views. |
| Evidence | [fixtures.py](../evaluation/fixtures.py) builds invoices independently of the checker. [run.py](../evaluation/run.py) scores them. See the [measurement protocol](evaluation.md). |

### State changes

By default a clean invoice starts approved. Questionable invoices enter review. The optional pre-posting investigation adds a blocking pending finding to a clean invoice. Only a cited, independently verified match can lift that hold automatically. Every human decision requires a note. A conditional update prevents two reviewers from saving competing decisions.

An investigation can propose a missing PO only when the supplier has exactly one fully matching order and the search was exhaustive. An alternate item name requires an explicit supplier and SKU entry in [catalogue.json](../samples/catalogue.json). Both exceptions require a matching ledger check, an order comparison, supporting tool citations and explicit confirmation of the latest proposal ID. The server checks the evidence again at confirmation. It preserves the original invoice and associates the confirmed order through the order claim. An unresolved or stale proposal cannot release a blocked invoice.

For every approved invoice, the client first looks up its normalized business key in the mock API. A 404 permits creation. The receiving API verifies the approved invoice and enforces a unique key in the ledger. A receipt moves the invoice to posted. An interruption between creation and confirmation leaves the record approved and retryable. The next lookup reuses the existing receipt.

The unique invoice key combines normalized supplier and invoice number. A separate order claim is reserved in the approval transaction. This handles changed numbers and competing requests under the one-bill-per-PO assumption. Existing approved and posted records are backfilled at startup. Split billing and reused numbers need another policy.

### Local endpoints

| Request | Result |
|---|---|
| GET `/api/workspace` | Orders, invoices without source bytes, bills, sample names, reader availability and recorded scores |
| POST `/api/invoices` | Multipart `file`, `mode` of `local` or `gemini` and optional `investigate_first=true` |
| POST `/api/samples/{name}` | Process a built-in sample or open one of three investigation cases |
| POST `/api/invoices/{id}/investigate` | Requires `X-InvoiceLens-Action: investigate`. Returns newline-delimited JSON events. |
| GET `/api/invoices/{id}/preview?page=1` | Server-rendered JPEG with page count in `X-Page-Count` |
| POST `/api/invoices/{id}/decision` | JSON containing `action` set to `approve` or `reject` and a `note`. Include `confirmation` with the proposal ID for an accepted link or alias. |
| POST `/api/invoices/{id}/send` | Retry an approved invoice or look up a previous receipt |
| GET `/api/report` | Download the committed benchmark results |
| GET `/api/agent-report` | Download the saved Gemini comparison including evidence and timing |

The mock ledger's `GET /history/{invoice_id}`, `GET /bills/{key}` and `POST /bills` run internally. The main web API does not expose a direct bill insertion route. The investigator has access only to related history.

### Function calling

Gemini receives normalized fields and the original findings. The available [native functions](https://ai.google.dev/gemini-api/docs/function-calling) are `search_orders`, `compare_order`, `lookup_item`, `inspect_source`, `check_ledger` and `finish`. The model chooses their order and may request independent checks together. Scope checks restrict identifiers to this invoice and discovered orders. Results are numbered E1, E2 and so on. The server returns the model's intact signed turn and the matching function responses. Only public tool inputs, results, citations, timing, status and templated explanations are recorded. No private reasoning, model response text or opaque signatures go to the browser.

The server rejects unauthorized actions, repeated calls, guessed references and unsupported conclusions. It can return an evidence error to the model once. It retries a transient 503 or transport timeout once within the original six requests. Quota errors stop immediately. Limits are eight evidence calls and a 90-second model/tool budget with a 20-second HTTP timeout. The UI shows the actual event stream, without a playback timer. Closing the stream does not undo an already committed transaction. A disconnected browser can reload the latest saved outcome.

## Verification

```sh
./start --lite --check
.venv/bin/python -m unittest discover -v
.venv/bin/python -m evaluation.run
npm run build
npm run test:browser
```

The browser script starts a disposable SQLite-backed instance on loopback port 18040, uses an installed Chrome and leaves screenshots at `.local/inbox.png` and `.local/phone.png`. It requires a desktop environment that allows local servers and browser automation. To check PostgreSQL separately, put `initdb` and `pg_ctl` on PATH and run `./start --check`. A supplied `DATABASE_URL` takes precedence over cluster management unless `--lite` is used. Use a database dedicated to this demo since startup creates tables and loads synthetic data.

For a clean repeat of the demo without touching saved decisions, stop the server and choose a fresh, dedicated database. Another option is a fresh checkout with its own `.local` folder. Do not delete your database to run the benchmark. The harness creates a temporary database automatically.

### Verification record for the investigation build

- TypeScript and Vite built successfully. Both PostgreSQL and SQLite startup checks passed. The original local reader and ledger run was byte-identical to the committed report.
- PostgreSQL 18.3 with psycopg 3.3.11 passed an additional disposable-cluster check. Three competing confirmations produced one approval. Parallel scan uploads produced one record. A retry and restart preserved the proposal and eight total bills. This test used scripted model responses.
- The isolated Chrome scenario passed on desktop and a 390 px viewport. It covered preview, review, uploads, duplicates, accounting and recorded evidence. After the build, `node scripts/browser.mjs --live` additionally sends a synthetic missing-order case to Gemini. The live browser run linked PO-4811, showed its evidence after refresh and required a note before posting to the test ledger. Both browser paths use disposable SQLite.
- The [benchmark notes](evaluation.md#agent-investigations) distinguish real Gemini calls, scripted tests and the existing local extraction report. No participant study or human invoice sign-off took place.
- Starlette warns that TestClient's current HTTPX integration is deprecated. The tested versions still work.

### Design and tooling

The table inbox began with Astryx's two-pane template. Its layout primitives, switch and buttons support a comparison table that stays readable on smaller displays. The interactive [pair figure](../src/pair.js) separates the bill from its order as a pointer crosses the rows. All information is also present in text. The underlying Hairline engine is included unchanged.

Hallmark guided the app-state and responsive checks. Unslop by [Damir Sokolovsky](https://heydamir.design/unslop) informed the restrained color and typography. Ponytail guided the one-process architecture. The 21st.dev catalog required sign-in, so no catalog components were copied. Its local checker flagged color literals in the theme definitions. Astryx's build check reported a missing optional theme package. Hallmark's static pass flagged the active navigation underline and an activity message, both backed by working controls and persisted state. Its headless browser was unavailable, so the visual review used Chrome directly.
