import hashlib
import os
from pathlib import Path

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from . import extract
from .accounting import accounting_api, send
from .checks import check, identifier, normalize, vendor
from .evidence import Evidence


class Agent:
    def __init__(self, store):
        self.store = store
        self.accounting = accounting_api(store)

    def read(self, data, name, mode, investigate=False):
        digest = hashlib.sha256(data).hexdigest()
        existing = self.store.find(digest)
        if existing:
            return existing["id"], True, False
        mime = extract.inspect(data)
        reader = "Local" if mode == "local" else os.getenv("GEMINI_MODEL", extract.MODEL)
        raw = (extract.local if mode == "local" else extract.gemini)(data, mime)
        doc = normalize(raw)
        order = self.store.order(doc.po)
        issues = check(doc, order)
        if investigate and not issues:
            issues.append(dict(code="pending", message="Waiting for an investigation before posting.",
                               row=None, blocked=True))
        identity = vendor(doc.supplier), identifier(doc.number)
        key = hashlib.sha256("\0".join(identity).encode()).hexdigest() if all(identity) else digest
        invoice_id, duplicate = self.store.save(digest, key, Path(name).name[:150], mime, data,
                                                 reader, raw, doc, issues)
        return invoice_id, duplicate, not issues

    async def ingest(self, data, name, mode="local", investigate=False):
        invoice_id, duplicate, clean = await run_in_threadpool(self.read, data, name, mode, investigate)
        if not duplicate and clean:
            await self.submit(invoice_id)
        return {"id": invoice_id, "duplicate": duplicate}

    async def submit(self, invoice_id):
        return await send(self.store, self.accounting, invoice_id)

    async def review(self, invoice_id, approve, note, confirmation=None):
        if approve and confirmation:
            item = self.store.invoice(invoice_id)
            run = self.store.latest(invoice_id)
            if not item or not run or run["id"] != confirmation or run["outcome"] not in ("link", "alias"):
                raise HTTPException(409, "This proposal has changed. Check the latest investigation.")
            evidence = Evidence(self, item)
            evidence.entries = run["evidence"]
            try:
                evidence.verify(run["outcome"], run["po"], run["citations"])
            except ValueError:
                raise HTTPException(409, "Evidence changed. Run a new investigation.")
            if self.store.related_bills(invoice_id, run["po"]):
                raise HTTPException(409, "A related bill appeared. Check accounting before continuing.")
        if not self.store.decide(invoice_id, approve, note, confirmation):
            raise HTTPException(409, "This decision is blocked or already recorded. Refresh the invoice.")
        if approve:
            await self.submit(invoice_id)
        return {"id": invoice_id}
