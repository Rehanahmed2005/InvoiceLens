# Development guide

## Decisions and boundaries

The project has one Python process and one web build. The model's only job is transcription. Its output goes through a bounded schema, normalization and auditable rules before any accounting call. Separating these stages makes it possible to test bad scans, arithmetic and retry behavior independently.

| Concern | Implementation |
|---|---|
| Input | [extract.py](../lens/extract.py) checks file signatures, decoded image size, PDF page count and an 8 MB limit. Images are PNG or JPEG. The local reader supports one page. Gemini accepts up to eight in this app. |
| Normalization | [checks.py](../lens/checks.py) parses Indian day-first dates and ISO dates, common supplier abbreviations and grouped amounts. It rejects ambiguous or negative money. Credits and non-INR bills need a different policy. |
| Routing | [agent.py](../lens/agent.py) coordinates transcribing, matching, review and submission. Both readers share the same checks. No second model judges the first. |
| Storage | [schema.sql](../lens/schema.sql) and [store.py](../lens/store.py) use bound parameters and one connection per transaction. The original bytes, raw transcription, normalized invoice and findings stay together. |
| Accounting | [accounting.py](../lens/accounting.py) implements HTTP lookup and creation in an independently addressable ASGI application. It shares the store so it can verify approval. No separate service or credentials are needed. |
| Interface | [main.tsx](../src/main.tsx) owns URL state and requests. [The inbox](../src/pages/table-inbox.tsx) shows the comparison. [Records](../src/pages/records.tsx) contains the order, ledger, upload, source and evaluation views. |
| Evidence | [fixtures.py](../evaluation/fixtures.py) builds invoices independently of the checker. [run.py](../evaluation/run.py) scores them. See the [measurement protocol](evaluation.md). |

### State changes

A clean invoice starts approved. A questionable invoice starts in review. Only a current review can transition to rejected or approved, and both decisions require a note. A conditional update prevents two reviewers from saving competing decisions. The approval path checks for non-overridable findings on the server.

For every approved invoice, the client first looks up its normalized business key in the mock API. A 404 permits creation. The receiving API verifies the approved invoice and enforces a unique key in the ledger. A receipt moves the invoice to posted. An interruption between creation and confirmation leaves the record approved and retryable. The next lookup reuses the existing receipt.

Duplicate prevention assumes the normalized supplier name and invoice number identify one bill. Suppliers reusing numbers across periods, different names for one supplier and split billing would require a stronger supplier identity and allocation model.

### Local endpoints

| Request | Result |
|---|---|
| GET `/api/workspace` | Orders, invoices without source bytes, bills, sample names, reader availability and recorded scores |
| POST `/api/invoices` | Multipart `file` and `mode` set to `local` or `gemini` |
| POST `/api/samples/{name}` | Process one of the two built-in upload examples |
| GET `/api/invoices/{id}/preview?page=1` | Server-rendered JPEG with page count in `X-Page-Count` |
| POST `/api/invoices/{id}/decision` | JSON containing `action` set to `approve` or `reject` and a `note` |
| POST `/api/invoices/{id}/send` | Retry an approved invoice or look up a previous receipt |
| GET `/api/report` | Download the committed benchmark results |

The mock ledger's `GET /bills/{key}` and `POST /bills` run internally. The main web API does not expose a direct bill insertion route.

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

### Verification record for this build

- The production TypeScript and Vite build, in-process SQLite smoke check, 22 automated tests and 96-invoice repeat run passed. The regenerated report was byte-identical to the recorded one.
- The browser render in the README used compiled UI code and recorded responses from the app's real synthetic workspace. Desktop and 390-pixel layouts, the differences switch, original invoice preview and required approval note were inspected in Chrome. Actual writes were tested through FastAPI's in-process test client.
- The build sandbox denied local sockets, PostgreSQL shared memory and the missing PostgreSQL driver download. Live PostgreSQL startup and the full browser-to-server scenario remain unverified. Gemini was tested with simulated HTTP responses. No real key, paid service, human observation or manual sign-off was used.
- Starlette emitted a TestClient deprecation warning about HTTPX on the installed version. The tested client remains functional. Check compatibility before upgrading the test stack.

### Design and tooling

The table inbox began with Astryx's two-pane template. Its layout primitives, switch and buttons support a comparison table that stays readable on smaller displays. The interactive [pair figure](../src/pair.js) separates the bill from its order as a pointer crosses the rows. All information is also present in text. The underlying Hairline engine is included unchanged.

Hallmark guided the app-state and responsive checks. Unslop by [Damir Sokolovsky](https://heydamir.design/unslop) informed the restrained color and typography. Ponytail guided the one-process architecture. The 21st.dev catalog required sign-in, so no catalog components were copied. Its local checker flagged color literals in the theme definitions. Astryx's build check reported a missing optional theme package. Hallmark's static pass flagged the active navigation underline and an activity message, both backed by working controls and persisted state. Its headless browser was unavailable, so the visual review used Chrome directly.
