# How to demonstrate and defend InvoiceLens

## Rehearse before the interview

Use synthetic data only. Install and run once with the [setup guide](README.md). The first Odoo download, PostgreSQL creation and front-end build are outside the demonstration. Confirm that the project behind the Gemini key has billing disabled and free quota. Stop any earlier InvoiceLens and ERP terminals with Ctrl+C. In two terminals at the repository root run the following commands in order.

```sh
# Terminal 1. Wait for the Odoo Community sandbox message.
./erp --fresh
# Terminal 2
./start --desk
```

Open [InvoiceLens](http://127.0.0.1:8040). Keep [the sample folder](samples/desk) handy. If the first terminal is already running the company you want, skip the reset. Start a batch just before your talk if inference is slow. Call it a batch you started earlier. A live run can exceed three minutes or hit a provider limit. The stored [first run](evaluation/desk-live.json) and [follow-up](evaluation/desk-confirm.json) are evidence you can show explicitly as recordings. **Run local example** executes the non-model control against real Odoo. Say which mode you are showing.

## Three-minute walkthrough

| Time | What to show | What to say |
|---|---|---|
| 0–30 s | Click **Investigate with Gemini** on the empty desk. Open **Business records**, then return to **Batches**. | “The buyer, warehouse and supplier describe the same purchase differently. These are independent purchase commitments, receipts and supplier invoices. The batch keeps running while I work elsewhere.” |
| 30–75 s | Select **AP-193021**. Show the blank printed order in **View original**. Open the cited purchasing, acceptance and Odoo rows. | “Gemini found PO-5837 for Nilgiri Works. GR-48051 records ten filter housings and two packs. The source stays unchanged. The proposed link is usable without a manual lookup.” |
| 75–110 s | Select **AP-193388** and **AP-193755** as their results arrive. | “Mango billed ten lamps. The warehouse accepted only nine. Konkan has two possible orders. One has five accepted brackets and two previously invoiced, leaving exactly three. The other has only one.” |
| 110–155 s | Return to a verified ready INR bill. Read its source and use **Approve & post**, enter an accurate test review note, then **Authorise bill**. Open **Accounting**. | “A resolution is a recommendation. I authorize the financial action. Odoo creates a draft, the client checks every line, requests posting and reads back the numbered, balanced entry. No money moves.” |
| 155–180 s | **New batch** → upload the same PDF from `samples/desk`. In a third terminal run `scripts/journal AP-193`. | “The upload hash short-circuits this repeat. The stronger protection is inside Odoo. Even a lost confirmation or two concurrent clients must converge on one supplier bill. This is a direct read of its journal.” |

Only claim a live result that actually appears. If the missing-reference investigation stops, show the stop reason, choose **Retry investigation** and move to another invoice. A posted bill has a journal number, matching debit and credit and a payment state of `not_paid`. Never describe a draft as posted.

**If Gemini stops.** Choose **Run local checks** on the failed attempt to use the same saved fields and real Odoo read. Describe this as a rules-only recovery. It keeps the Gemini attempts visible and still requires approval.

**Optional recovery demonstration.** AP-193122 initially lacks delivery support. Use **Import records** with [acceptance.json](samples/desk/acceptance.json). The new warehouse receipt covers 18 brackets and two packs. The worker revisits the affected supplier. Open the earlier run to show what changed. To start over, stop both terminals and rerun the two commands. Old databases stay on disk.

## The business problem

A purchase order records what the company agreed to buy, at which price and from whom. A goods receipt records what it accepted. An invoice records the supplier's claim. Accounts payable compares all three before recognizing a liability. A service agreement plus accepted hours can provide equivalent support for services. Without an authorized commitment or supporting evidence this implementation holds the bill.

For the Konkan example, only three of the five accepted L585 units are still billable on PO-6270. The invoice asks for exactly three. The separately purchased fastener packs also have to fit. PO-6184 has one accepted bracket. Comparing the invoice with the original ordered amount alone would miss both partial billing and earlier invoices. A second claimant cannot reuse the same units once an approval reserves them.

For Nilgiri, ten units at ₹2,740.59 make ₹27,405.90. Two packs at ₹129.50 add ₹259.00. This fixture's zero tax rate gives **₹27,664.90**. A vendor bill recognizes an expense and a payable. With purchase tax, the journal may also include a tax line. Posting records the liability. Payment is a separate transaction and is outside this project.

## How the agent actually works

1. [FastAPI](lens/app.py) accepts local requests. The [desk](lens/desk.py) validates files, checks hashes and stores work in PostgreSQL. It persists progress so closing a tab does not cancel the batch. Only one worker owns this small desk.
2. The [reader](lens/extract.py) uses layout-aware extraction on sample PDFs or Gemini vision when selected. [Normalization](lens/threeway.py) handles currency prefixes, spaces, supplier abbreviations, date formats and decimal strings. Uncertain transcription, missing fields, repeated lines, invalid dates or arithmetic errors prevent a release.
3. [Gemini](lens/buyer.py) sees the normalized invoice, any intrinsic arithmetic error and named function declarations. It chooses calls and arguments. The host validates those arguments and performs the work. Each result gets an evidence ID. The next request includes those results and Google's original structured turn, including any required opaque signatures. Only actions, returned evidence, warnings and the validated conclusion appear in the desk.
4. Available reads include supplier identity, purchase commitments, acceptances for a particular discovered order, prior invoice allocations and Odoo bills. Gemini can ask for several independent reads together. It can only name a printed or discovered order for acceptance lookup. No function receives arbitrary SQL, URLs, file paths or a payment method.
5. Gemini calls `finish` with a finding, order ID and citations. Python verifies the specific claim against the books. It can challenge unsupported evidence once. A positive recommendation requires the correct order, acceptance, billing history and ledger evidence. Alternate supplier names require a master lookup. Competing plausible orders require additional checks. An unsupported outcome, timeout, quota response or repeated call can never authorize a write.
6. [The runner](lens/investigate.py) limits a desk investigation to six model requests including up to two transient retries, eight evidence calls and 90 seconds. The original investigator used one transient retry. Vision is separate. A subsequent manual retry or new evidence starts a fresh bounded investigation. A quota error pauses queued model work.
7. A reviewer must supply a note and confirm the current decision. The server rereads Odoo and recomputes eligibility. A serialized transaction saves the authorization and quantity reservation. If a crash interrupts submission, the job can resume from its approved state. An unconfirmed write retains the reservation.

## What is intelligent and what is deliberately ordinary

The model chooses a query plan, interprets alternative evidence, and proposes the precise business outcome. It can discover a reference, gather receipts for competing orders, reject a hypothesis or request more evidence after a challenge. The output is observable and independently checkable. The workflow does not reveal chain-of-thought.

Ordinary code is better at arithmetic and policy enforcement. The same SKU must exist. Descriptions must match a canonical name or explicitly approved alias. For each SKU the available units equal the lesser of ordered and accepted units, minus billed or reserved units. Unit prices must agree. Decimal arithmetic rounds to two places with ties away from zero for positive values. Each extension, subtotal, tax and total is checked. A supplier cannot teach the system a new alias through the invoice.

**Is the model necessary?** On this bounded synthetic domain the exhaustive rules control performed better. Be explicit about that. For a fixed intake with full structured records, use the cheaper control. Gemini demonstrates a different capability, choosing among scoped business reads and adapting to evidence under a budget. A customer pilot would need to measure its benefit on genuinely varied documents, changing systems and costly lookups. The present study establishes supported investigations and recoveries. It cannot establish a business return.

## Odoo and duplicate protection

The [client](lens/odoo.py) sends authenticated JSON-2 requests to a separate local Odoo Community installation. The database selector and expiring credential come from a private file. An explicit trusted import can create supplier contacts. During investigation only lookups are available. The test company uses the generic chart, an INR base and synthetic taxes. No accounting SaaS plan is involved.

A file digest catches identical uploads. The normalized supplier ID and invoice number form the business identity even when a PDF is rerendered. The application checks prior allocations, draft and posted vendor bills. The [small ERP add-on](erp_addons/lens_guard/__init__.py) enforces unique supplier mappings and bill keys. Odoo's native `account.move.create` creates the draft. The client checks identity, date, currency, account, quantities, prices, tax IDs, totals and balance. It calls `action_post` only for a verified draft and reads back the journal lines. The application has up to three submission attempts.

If a response disappears after a commit, another attempt looks up the identity first. It can continue a matching draft or verify the existing posted bill. Concurrent creators can both see “absent” but the ERP constraint allows at most one matching key. A different amount, partner mapping or mismatching reference blocks the action. This gives an idempotent effect for this integration. It does not guarantee exactly-once message delivery across systems.

## What an interviewer may challenge

**What failed?** The first ERP import returned 403 because the integration user could read suppliers but lacked contact creation. The sandbox now grants that specific permission. The generic chart reset the base currency during setup, so bootstrap selects INR after loading the chart and asserts it. A model pilot repeated an earlier tool after omitting its citation. The challenge now identifies existing evidence. Provider errors interrupted the first scored cohort. A separate follow-up tested a second bounded retry. See the [complete failure record](evaluation/REPORT.md).

**What did the interview rehearsal reveal?** The [first pass](evaluation/browser-live.json) took about 87 seconds through investigation in automated Chrome. The blank reference cleared and the lamp shortage was held. The other two runs stopped. A receipt import for Pebble happened while a Konkan retry was running. The worker treated every change to the books as relevant. It discarded a correct Konkan result and tried again, hitting a timeout. The [saved attempts](evaluation/browser-attempts.json) exposed the problem. Now the worker compares the affected supplier, orders, printed reference, allocations and acceptances before invalidating a decision. Two tests cover related and unrelated imports.

**How did you prevent evaluation leakage?** The generator assigns business events and expectations before invoking product code. The model receives no label file, split, scenario name, filename, answer, expected tool list or test results. The controlled benchmark does reuse layout templates and numeric ID suffixes. That is a real limitation. The interview samples use independent number series. A better external validation would use blinded records prepared by a different person.

**How would it handle a price increase?** Return the contracted price and the invoice price. Hold until an authorized amendment is available. The demo imports new records and uses immutable commitments. It has no in-place amendment workflow.

**Can it handle GST?** It checks a single explicit rate on tax-exclusive amounts. It has no statutory determination of tax jurisdiction, input credit, reverse charge or filing. A real deployment would need those rules and reconciliations from the customer's tax system.

**What happens when two batches race?** One worker and a serialized approval path protect local reservations. The second recommendation becomes stale after a related approval. ERP uniqueness covers concurrent API clients. The system does not implement multi-tenant leases or distributed financial transactions.

**What should change first for a customer?** Verify the customer's PO, acceptance, vendor and credit-note semantics. Define approval roles and document retention. Start in read-only shadow mode on consented data. Include ambiguous cases, missing documents and exceptions that ordinary code already resolves. Measure reviewer effort separately. There are no customer, human-time or adoption claims here.

## Reading the numbers

The [evidence map](RESUME_EVIDENCE.md) gives the exact counts and commands. Detection counts invoices with planted problems. Precision divides correct flags by all flags. Recall divides correct flags by all planted cases. The false-positive denominator contains only clean invoices. A blocked technical failure does not earn a detected mismatch on a planted case. It counts against a clean case. A completed investigation needs the right decision and order or blocking reason. Only a correct evidence-backed repair counts as a resolution. A correct refusal remains an escalation. Reference-tool coverage measures how many expected kinds of evidence were retrieved. Extra calls include redundant or optional checks. Each Odoo success must be a unique posted record with balanced journal lines. A retry is successful only after that verification.
