# InvoiceLens

An invoice arrives with a blank purchase order number. InvoiceLens can search the supplier’s orders, compare the items and check for an existing bill. A reviewer sees which records Gemini consulted, what matched and which decision still needs a person.

**Python · FastAPI · PostgreSQL · Gemini function calling · React · TypeScript**

![A live Gemini run found PO-4811, compared four lines and checked the test ledger](docs/investigation.png)

## Run locally

Use macOS or Linux, Python 3.11–3.14, Node 22.13+ with npm and PostgreSQL 15+ with `initdb` and `pg_ctl` on `PATH`. Initial installation needs internet access. The launcher uses uv when available and falls back to venv and pip.

```sh
git clone https://github.com/Rehanahmed2005/InvoiceLens.git
cd InvoiceLens
./start
```

Open [InvoiceLens](http://127.0.0.1:8040) and stop with Ctrl+C. The launcher manages a private PostgreSQL cluster in `.local/postgres` on its own Unix socket. A dedicated empty `DATABASE_URL` in `.env` overrides it. For a separate SQLite demo without PostgreSQL, run `./start --lite`.

Both modes seed ten invoices and twelve orders. Restarting preserves decisions. **No key is required** to try the local checker, review invoices or explore recorded Gemini calls in **Evaluation**.

## A two-minute demo

1. Open **Evaluation → Missing PO** and expand each evidence row. This is a saved live run on synthetic data. Two orders shared a supplier and one matched every line.
2. Open **INV-1048**. Meridian Office billed ₹5,250 per chair against ₹4,850 and billed 12 cable trays against 10 ordered. The excess is ₹4,908.80 including tax. Toggle **Differences only** and inspect **View original**. A reviewer can accept a commercial change with a note. **INV-1046** has a tax error that blocks posting.
3. With [Gemini configured](#optional-gemini-setup), choose **Upload invoice → Missing order number → Run with Gemini**. Watch the actual calls for INV-1051. Expand the cited records and confirm the proposed link only if supported. **Accounting** shows the resulting test receipt. **Activity** keeps the review note.
4. Try **Possible second bill**. INV-1049 has a different number from a posted bill for the same order. Look for the original receipt. Uploading an identical file returns the existing invoice immediately.
5. **Different product name** tests an approved alias. Try this before posting the matching scan INV-1037. They intentionally share PO-4810 and only one bill can claim an order. Use a fresh demo database for a clean repeat.

![The invoice inbox with two highlighted differences and a Gemini investigation action](docs/inbox.png)

## What makes the decisions

- **Read.** The local reader extracts single-page PDF text and recognizes the sample scans using fixed-grid OCR. The optional Gemini reader accepts other layouts and PDFs up to eight pages. Both produce the same validated invoice schema.
- **Verify.** [Python checks](lens/checks.py) normalize names, dates and amounts, join by SKU and independently recompute extensions, subtotal, tax and total with Decimal arithmetic. Clean invoices normally post immediately. Select **Investigate before posting** to hold a clean invoice for a separate investigation.
- **Investigate.** On an explicit request, [Gemini](lens/investigate.py) selects [read-only tools](lens/evidence.py) and can adapt its next calls to evidence it receives. The server streams calls and results, validates the cited outcome and renders an explanation from verified records. A run has at most six model requests, eight evidence calls and a 90-second budget. Private model reasoning is excluded.
- **Decide.** Only a clean held match with a verified comparison and ledger check can post automatically after investigation. Recovered PO links and approved catalogue aliases require a person to confirm the exact proposal with a reason. Ambiguous matches, unresolved calculations and related receipts remain on hold.
- **Post.** The [mock accounting API](lens/accounting.py) looks up receipts before writing and verifies the stored approval. Unique constraints cover the file digest, supplier and invoice identity, order claim and ledger entry. A retry can recover a lost receipt. No real payments are possible.

The project assumes one complete INR invoice per PO and one tax rate. Add orders with new IDs via `.local/orders.json` following [the example](samples/orders.json), then restart. Existing orders are immutable. The app is for one user on loopback, has no multi-user authentication and stores originals locally. Use synthetic data only.

## Optional Gemini setup

Keep additional spending at **₹0**. Use a project with billing disabled and verified [free model access](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite) and remaining quota. A consumer subscription does not verify API billing. The app cannot inspect your billing status.

1. If `.env` is absent, copy [.env.example](.env.example) to `.env`. Enter the key locally as `GEMINI_API_KEY`. The default model is `gemini-3.1-flash-lite`.
2. Set `GEMINI_FREE_TIER_CONFIRMED=1` only after verifying the project. Run `chmod 600 .env` and `git check-ignore .env`. Never commit the key.
3. Restart. Choosing the Gemini **reader** sends the file to Google. **Run with Gemini** sends normalized invoice fields, findings and relevant tool results. These are separate choices. Quota errors stop the run.

## Measured results

The [final investigation run](evaluation/agent-results.json) used real Gemini inference on ten synthetic development cases. The original policy completed **7/10** tasks. Gemini plus the new safeguards completed **9/10**, routed **10/10** correctly and produced **2/2** verified proposals for human confirmation. One adversarial case timed out and stayed in review. All required tool types were selected in **10/10** cases, with **6 of 33** calls outside the predefined rubric. This small comparison includes policy changes. See the [scoring rules, pilots and limitations](docs/evaluation.md#agent-investigations).

The [original local-reader experiment](evaluation/results.json) caught **76/84** planted mistakes, read **2,494/2,688 fields** across 96 synthetic documents (92.78% combined, 85.57% on the 48-case holdout) and separately posted **30 test bills with zero duplicates** after 120 repeat attempts. These figures measure the local reader and a SQLite replay. Human timing and manual sign-off remain unmeasured.

| Command | Purpose |
|---|---|
| `./start --check` or `./start --lite --check` | Check the built app and seed counts in process |
| `./start --port 8042` | Use another loopback port |
| `.venv/bin/python -m unittest discover -v` | Test rules, protocol, approval controls, recovery and saved scores offline |
| `npm run test:browser` | Exercise the app with installed Chrome, port 18040 and an isolated SQLite database |
| `.venv/bin/python -m evaluation.run` | Rebuild the original local benchmark |
| `.venv/bin/python -m evaluation.agent` | Run the ten-case rules baseline without Gemini |
| `.venv/bin/python -m evaluation.agent --live --limit 1 --budget 6` | Opt in to one live synthetic case after setup |

Built with Codex. The interface uses Astryx and Lucide. The paired documents use [Hairline](https://lucasmarkes.com/lab/hairline) by Lucas Markes. See [development notes](docs/development.md), [API docs](http://127.0.0.1:8040/docs) and the [session handoff](HANDOFF.md).
