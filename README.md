# InvoiceLens

A local invoice review agent for a small purchasing team. It reads a supplier bill, checks each item against a purchase order, and sends approved bills to a test accounting API. Reviewers can inspect the original document, see exactly what changed and record a decision.

**Python / FastAPI · PostgreSQL · Gemini API · React / TypeScript**

![InvoiceLens showing an extra two cable trays and a higher chair price on INV-1048](docs/inbox.png)

## Run it

Use macOS or Linux with Python 3.11–3.14, Node 22.13+ with npm, and PostgreSQL 15+ with its server tools on PATH. The launcher uses uv when available and falls back to venv and pip. The initial dependency install needs internet access.

```sh
git clone https://github.com/Rehanahmed2005/InvoiceLens.git
cd InvoiceLens
./start
```

Open [InvoiceLens](http://127.0.0.1:8040). **No Gemini key is needed for the demo.** Stop with Ctrl+C. The launcher initializes a private PostgreSQL cluster under `.local/postgres` on its own Unix socket. It leaves other servers alone. You can supply a dedicated empty database through `DATABASE_URL` in `.env` instead.

For a quick run without a PostgreSQL server, use `./start --lite`. This stores a separate SQLite database at `.local/demo.db`. Both modes seed ten invoices and twelve orders on first use. Restarting preserves decisions. All invoice and accounting data in the demo is synthetic.

| Command | Purpose |
|---|---|
| `./start --check` | Initialize PostgreSQL and check the built application without opening a web port |
| `./start --lite --check` | Check the portable demo in process |
| `./start --port 8042` | Run on a different loopback port |
| `.venv/bin/python -m unittest discover -v` | Test arithmetic, input validation, review decisions, duplicate handling, recovery and scoring |
| `.venv/bin/python -m evaluation.run` | Rebuild the 96-document benchmark and write `.local/results.json` |
| `npm run test:browser` | Run the isolated Chrome scenario, with Chrome installed and port 18040 free |

## A two-minute walkthrough

1. Open **INV-1048**. Meridian Office charged ₹5,250 per chair instead of ₹4,850 and billed 12 cable trays against an order for 10. The difference is **₹4,908.80 including tax**. Select **Differences only** and compare **View original** with **PO-4821**.
2. Reject the bill with a reason, or approve a simulated amendment. An approval creates a receipt under **Accounting**. **Activity** preserves the findings and decision.
3. Open **INV-1046**. Its tax differs from the order rate. The application requires a correction before posting.
4. Choose **Upload invoice** and try **INV-1037.png**. Its matching lines post automatically. Try the same scan again. The existing record opens and the ledger count stays the same. **INV-1038.pdf** offers a fresh price exception.
5. Open **Evaluation** for measured results and download the case-level report.

The [sample documents and purchase orders](samples/) are included. For additional orders, copy the shape of [orders.json](samples/orders.json) into a new `.local/orders.json` array and restart. Use new order numbers, unique SKUs, ISO dates, INR and decimal strings. The loader validates extensions. Imported orders are immutable so later edits cannot silently change a past decision.

## What runs where

```mermaid
flowchart LR
  A[PDF or image] --> B{Reader}
  B -->|Local| C[PDF text or grid OCR]
  B -->|Opt in| D[Gemini structured output]
  C --> E[Normalize and check]
  D --> E
  P[(Purchase orders)] --> E
  E -->|All checks pass| G[Approved]
  E -->|Findings| F[Review]
  F -->|Documented exception| G
  F -->|Reject| R[Request correction]
  G --> H[Look up bill]
  H -->|Absent| I[Create bill]
  H -->|Exists| J[Reuse receipt]
  I --> J
```

- **Reading.** The local reader extracts PDF text and recognizes the fixed-pitch fields on sample scans with Pillow and PDFium. It estimates skew from the printed rule and compares glyphs at several brightness thresholds. Other layouts and longer PDFs use the optional Gemini reader. The model sees the document and a transcription schema. It has no accounting tools or order data.
- **Checking.** [The checker](lens/checks.py) normalizes supplier aliases, identifiers, dates, quantities and rupee amounts. It joins by SKU, independently computes line extensions, sums the printed lines, checks tax against the order rate, and reconciles the invoice total using decimal arithmetic. The demo models one full order per invoice. It does not allocate partial deliveries, discounts or multiple tax rates.
- **Review.** A person may accept a quantity or unit-price exception with a reason. Missing items, dubious transcription, arithmetic errors, mismatched supplier, order, date or currency prevent posting. An unreadable or unsupported file returns an explicit upload error. A rejected invoice can be replaced by a corrected file.
- **Posting.** A content digest catches repeated files. An indexed supplier and invoice-number key covers re-encoded copies. [The accounting client](lens/accounting.py) uses HTTPX to call a second FastAPI app over ASGI. It checks for an existing bill first. A database uniqueness constraint handles racing requests. If the receipt is lost after insertion, a retry looks it up before attempting another write. This mock works in process without third-party accounts.
- **Interface.** Vite builds a React inbox, order register, test ledger and evaluation view. FastAPI serves them together. Run `npm run dev` alongside `./start` for hot reload. [Local API docs](http://127.0.0.1:8040/docs) are available while running.

## Optional Gemini setup

The zero-cost path is local. For a live model run, use only a Gemini API project on the **free tier with billing disabled**. Check [Google's pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite) and available quota first. A consumer subscription is not proof of the project's billing status. InvoiceLens cannot inspect that status.

Copy `.env.example` to `.env`, add `GEMINI_API_KEY`, then restart. Choose **Gemini** on an upload to send that document to Google. Use synthetic files. The key stays on the server. The reader uses [inline document input](https://ai.google.dev/gemini-api/docs/document-processing) with a [JSON response schema](https://ai.google.dev/api/generate-content). The model name is configurable. There are no automatic paid fallbacks or retry loops.

## Measured evidence

| Local experiment | Observed result |
|---|---:|
| Planted error types identified at the correct location | 76 / 84 |
| Fields read correctly across 96 synthetic documents | 2,494 / 2,688 (92.78%) |
| Accuracy on the separate 48-document holdout | 85.57% |
| Clean controls blocked or unreadable | 2 / 24 |
| Incorrect approvals among planted-error cases | 0 / 72 |
| Distinct approved bills posted in a separate test | 30 / 30 |
| Duplicate bills after 60 upload replays and 60 send retries | 0 |

These are local reader results on a known template family. The ledger experiment used the SQLite demo adapter. The [methodology](docs/evaluation.md) includes missed cases, the held-out split, and the limits of each claim. The [recorded JSON](evaluation/results.json) contains the raw counts, software versions and per-document errors. Gemini accuracy, human time saved and manual sign-off remain unmeasured.

## Scope and development

InvoiceLens is a single-user local portfolio project. It has no multi-user authentication and stores originals and decisions in its local database. Keep it on loopback. Use only test data. Nothing here initiates payments.

Built with Codex. The two-pane layout and controls use Astryx, the icons use Lucide, and the interactive document pair uses the [Hairline](https://lucasmarkes.com/lab/hairline) engine by Lucas Markes. [Development notes](docs/development.md) cover implementation choices, test coverage and reproduction.
