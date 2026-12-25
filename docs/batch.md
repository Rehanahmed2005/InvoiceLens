# Batch desk operator guide

The original demo and the batch desk are separate. The desk uses its own PostgreSQL database and requires an independent Odoo process. It ignores `DATABASE_URL`. Use synthetic data. A local reviewer is trusted to supply records and authorize the final bill. There are no login roles, identity verification, encrypted document storage or production controls.

## Environment

Start `./erp` and wait for its sandbox message, then `./start --desk`. Open [the desk](http://127.0.0.1:8040). Run `./start --desk --check` instead of the server for a local database smoke test. Stop both with Ctrl+C before resetting. `./erp --fresh` creates a random test database and rotates the local ERP credential. The desk takes that same name on a **different** PostgreSQL cluster. Older database files remain on disk and the launcher selects only the current pair. Avoid repeated resets on a small disk.

| Component | Location and boundary |
|---|---|
| Batch UI and FastAPI | 127.0.0.1 port 8040, same-origin mutations with a custom action header. One worker protected by a PostgreSQL advisory lock. |
| App data | Unix socket in `.local/postgres`, port 55432. Desk records, PDF or image bytes, normalized observations, source hashes, evidence, approvals and status. |
| Odoo Community 19 | Separate 127.0.0.1 port 18069, no scheduled jobs, no public DB listing. Private test cluster in `.local/erp/pg`, Unix socket port 55433. |
| ERP credential | A private 30-day API key for a test accounting user with contact creation. Random admin password. `.local/erp/config.json` mode 0600. The application accepts only its pinned loopback URL, a sandbox DB name, company name and INR currency. Use a fresh sandbox after expiry. |
| Google | See [setup](../README.md#optional-gemini-setup). Keep billing disabled. Never put the key in the UI, command line or Git. Confirmation is local configuration, not a billing check. |

The [installer](../scripts/install-odoo) uses uv and Odoo's [source installation approach](https://www.odoo.com/documentation/19.0/administration/on_premise/source.html) with a sparse Git checkout. Python 3.12 runs the upstream pinned requirements with a binary PostgreSQL driver. Unused LDAP, system libmagic and gevent worker dependencies are excluded. Odoo files, dependencies and logs are ignored. If installation is interrupted, rerun `scripts/install-odoo`. Check `.local/erp/odoo.log` locally for errors. Do not share the log or credentials. On macOS put the PostgreSQL installation's bin directory on PATH. A long Unix socket path can prevent startup. Use a short path with no spaces.

## Supply business data

1. Use **Business records → Import records** to load UTF-8 JSON. Download the [complete example](../samples/desk/records.json). Each import appends to the current company. Supply only the arrays that changed. Use new IDs on subsequent imports. No invoice text or model call can add master data.
2. Upload PDFs, JPEGs or PNGs with **New batch**. Maximum 25 files, 8 MB each, 32 MB for the multipart request, eight PDF pages or 20 megapixels per image. The supplied PDF layout can be read locally. Choose **Gemini · other PDFs and images** for unfamiliar layouts. Use the vision reader only with synthetic data you can send to Google.
3. Return to **Batches**. The worker continues with the tab closed. Select an invoice to inspect the source, evidence IDs and earlier attempts. **Awaiting evidence** can resume automatically after a relevant import. **Check failed** requires attention if retries were exhausted. **Retry investigation** uses the saved transcription when one exists. To correct an incorrect transcription reject it and upload a corrected source with different bytes.
4. Verify the source before confirming **Approve & post**. Check **Accounting** for the journal number. **Reconcile with Odoo** checks for an existing draft or posting before retrying an interrupted submission. It keeps the original quantity reservation.

After a failed model run with saved fields, **Run local checks** switches that document to the separate deterministic path. Earlier Gemini attempts remain visible. A local recovery still requires the same live Odoo recheck and reviewer approval before posting.

Minimal complete export for an independent example

```json
{
  "vendors": [{"id":"VN-301","name":"Ridge Supply Private Limited","aliases":["Ridge Co"]}],
  "orders": [{
    "id":"PO-517","vendor":"VN-301","date":"2026-04-03","kind":"goods",
    "currency":"INR","tax":"18",
    "lines":[{"sku":"R120","name":"Felt pad","aliases":["Desk pad"],"qty":"10","price":"125.50"}]
  }],
  "receipts": [{"id":"GR-77","order":"PO-517","date":"2026-04-05","units":{"R120":"8"}}],
  "history": [{"id":"OLD-92","order":"PO-517","date":"2026-04-06","units":{"R120":"3"}}]
}
```

Use uppercase letters, numbers and hyphens for codes. Supply decimal strings and ISO dates. Keep unit prices and quantities positive, up to two fractional digits. Supported rates are 0, 5, 12 and 18 percent, with one tax-exclusive rate per document. A service agreement uses `kind: "service"` and its signed acceptance uses the same units format. A blank printed reference needs exactly one verified authority. Pure non-PO spend without an agreement stays on hold. Original printed values remain intact.

The example allows five units now. Eight were accepted and three already billed. The history array also receives internal reservations after approval. History imports describe prior allocations, not invoices to post. A delivery correction adds **incremental** accepted units. Never reimport the full cumulative amount. A signed receipt or history row must reference a known order and SKU. Imports validate the combined snapshot before updating local data. Supplier creation in Odoo is idempotent and separate. A failed multi-supplier import can leave mapped contacts there. Retry the same export after resolving the issue. Existing records are immutable in this prototype.

## Important limits

- A normal batch can use **Gemini** or **Local checks**. The latter runs the exhaustive deterministic search and the Odoo read without a model. A live investigation has six request slots, eight read calls and a 90-second budget. A separate vision transcription, if selected, has a separate timeout. Evidence imports can trigger new runs for affected suppliers in the originally selected mode.
- The desk supports INR, USD, EUR and GBP matching in the same currency. Foreign posting is deliberately blocked without an exchange-rate source. The sandbox uses the generic chart with synthetic purchase taxes. It is unsuitable for statutory GST, withholding, payment, compliance or filing.
- One authorized order per bill, one row per SKU, no credit notes, fees, mixed tax regimes or split allocations across orders. A printed order belonging to another supplier is a conflict. A missing or nonexistent reference is repairable only with unique support. A new import can change a recommendation. Approval always checks current records.
- A late receipt, suspended model, unverified Odoo record, duplicate or changed supplier mapping must never silently release funds. There is no payment endpoint. Failed submissions keep their reservation. Permanent mismatches require a human to reconcile them in the sandbox or reset it.
- The worker scans persisted jobs and reads a small supplier snapshot into memory. This fits a local demo. A multi-tenant production deployment would need access control, protected source retention, least-privilege ERP roles, durable work leases and explicit reconciliation for reversals. Do not expose these servers publicly.
