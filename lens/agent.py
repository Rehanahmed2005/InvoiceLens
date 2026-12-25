import hashlib
import os
from pathlib import Path

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from . import extract
from .accounting import accounting_api, send
from .checks import check, identifier, normalize, vendor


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
        if not self.store.decide(invoice_id, approve, note, confirmation):
            raise HTTPException(409, "This decision is blocked or already recorded. Refresh the invoice.")
        if approve:
            await self.submit(invoice_id)
        return {"id": invoice_id}
