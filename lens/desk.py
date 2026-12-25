"""Single-process PostgreSQL desk. Evidence and approvals survive browser and worker exits."""
import asyncio
import hashlib
import json
from contextlib import asynccontextmanager, suppress
from typing import Literal

import httpx
from fastapi import File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from . import extract
from .buyer import examine, explanation
from .checks import D, Invoice, identifier, money
from .investigate import configured
from .odoo import ERPError, Odoo
from .store import ROOT, now, uid
from .threeway import Books, allocation, clean, reconcile

SAMPLES = ROOT / "samples/desk"
RETRY = {"waiting", "failed", "hold"}
PENDING = {"queued", "authorised"}


class Action(BaseModel):
    action: Literal["approve", "reject", "retry", "local"]
    note: str = Field(default="", max_length=500)
    confirmation: str = ""
    run: str = ""


def put(q, job):
    q("UPDATE desk_jobs SET body=? WHERE id=?", json.dumps(job), job["id"])


def jobs(q):
    return [json.loads(r["body"]) for r in q("SELECT body FROM desk_jobs ORDER BY created")]


def read(q, key):
    row = q("SELECT body FROM desk_jobs WHERE id=?", key).fetchone()
    if not row:
        raise HTTPException(404, "Document not found.")
    return json.loads(row["body"])


def books(q):
    return Books.model_validate_json(q("SELECT body FROM desk_books WHERE id=1").fetchone()["body"])


def commit_books(q, records):
    q("UPDATE desk_books SET body=?, revision=revision+1 WHERE id=1", records.model_dump_json())


def revision(q):
    return q("SELECT revision FROM desk_books WHERE id=1").fetchone()["revision"]


def restart(job):
    if job.get("trace") or job["events"]:
        job["previous"].append(dict(mode=job["mode"], trace=job.pop("trace", None),
                                    events=job["events"], summary=job["summary"]))
    job.update(status="queued", summary="Awaiting investigation.", events=[], decision=None, run=uid())


def finding(doc, result, records, summary):
    """Explain a verified discrepancy in terms a reviewer can check against the source."""
    reason = result["issue"]
    order = next((o for o in records.orders if o.id == result["order"]), None)
    if order:
        if reason == "currency":
            return f"Invoice in {doc.currency}, order in {order.currency}. Ask for a corrected bill."
        if reason == "tax":
            expected = money(D(doc.subtotal) * D(order.tax) / 100)
            return f"Tax is {doc.tax}. At {order.tax}% the order allows {expected} {order.currency}."
        for i in doc.lines:
            target = next((x for x in order.lines if x.sku == i.sku), None)
            if not target:
                continue
            b = result["balance"][i.sku]
            if reason == "price" and D(i.price) != D(target.price):
                return f"{i.sku} costs {i.price} {doc.currency} per unit. {order.id} specifies {target.price}."
            available = min(D(b["ordered"]), D(b["accepted"])) - D(b["billed"])
            if reason in {"quantity", "previous billing", "short delivery", "missing receipt"} and D(i.qty) > available:
                return (f"{i.sku} · {i.qty} billed now. {b['ordered']} ordered, {b['accepted']} accepted, "
                        f"{b['billed']} already billed. Only {available} available.")
    return {
        "ambiguous": "Multiple orders cover these items. Request a supplier reference before allocating units.",
        "duplicate": "This supplier and invoice number already appear in billing records. Do not post again.",
        "no supporting order": "No purchase order or accepted service agreement supports this spend.",
        "supplier conflict": "The printed order belongs to another supplier. Confirm the vendor identity.",
        "ledger conflict": "Odoo contains an unallocated or inconsistent bill. Reconcile the supplier history.",
    }.get(reason, summary)


class Desk:
    def __init__(self, store, erp=None):
        self.store = store
        self.erp = erp or Odoo()
        self.mutations = asyncio.Lock()
        self.wake = asyncio.Event()

    @asynccontextmanager
    async def lifespan(self):
        with self.store.transaction() as q:
            q("CREATE TABLE IF NOT EXISTS desk_books(id INTEGER PRIMARY KEY, body TEXT, revision INTEGER)")
            q("INSERT INTO desk_books VALUES(1,?,0) ON CONFLICT DO NOTHING", Books().model_dump_json())
            q("""CREATE TABLE IF NOT EXISTS desk_jobs(
                id TEXT PRIMARY KEY, digest TEXT UNIQUE, created TEXT, mime TEXT, source BYTEA, body TEXT)""")
            for job in jobs(q):
                if job["status"] in ("reading", "investigating", "posting"):
                    job["events"].append(dict(type="retry", message="Resuming interrupted work."))
                    if job["status"] == "posting":
                        job["status"] = "authorised"
                    else:
                        restart(job)
                    put(q, job)
        self.wake.set()
        worker = asyncio.create_task(self.worker())
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

    def state(self):
        with self.store.transaction() as q:
            return dict(records=books(q), jobs=jobs(q), sandbox=self.erp.config["db"], gemini=configured())

    async def update_records(self, data):
        async with self.mutations:
            with self.store.transaction() as q:
                before = books(q)
                try:
                    after = before.merge(data)
                except (ValueError, TypeError) as exc:
                    raise HTTPException(422, "Check IDs, dates, quantities and references. Duplicate or invalid records.") from exc
            try:
                await self.erp.provision(after.vendors[len(before.vendors):])
            except (ERPError, httpx.HTTPError) as exc:
                raise HTTPException(503, "Could not verify suppliers in Odoo. Start ./erp and check the mappings.") from exc
            with self.store.transaction() as q:
                commit_books(q, after)
                for job in jobs(q):
                    if job["status"] not in {"waiting", "ready", "hold", "failed"} or not job.get("doc"):
                        continue
                    doc = Invoice(**job["doc"])
                    if before.scope(doc) != after.scope(doc):
                        restart(job)
                        put(q, job)
        self.wake.set()

    async def enqueue(self, files, mode):
        if not 1 <= len(files) <= 25:
            raise HTTPException(422, "Choose one to 25 invoices.")
        if mode != "rules" and not configured():
            raise HTTPException(409, "Configure the free Gemini key or choose local checks.")
        accepted, duplicates, invalid, checked = [], [], [], []
        batch = uid()
        for name, data in files:
            digest = hashlib.sha256(data).hexdigest()
            try:
                mime = await asyncio.to_thread(extract.inspect, data)
            except (extract.DocumentError, ValueError, OSError):
                invalid.append(name)
                continue
            checked.append((name, data, mime, digest))
        with self.store.transaction() as q:
            for name, data, mime, digest in checked:
                key = uid()
                job = dict(id=key, batch=batch, run=uid(), created=now(), file=name[:160], mode=mode,
                           status="queued", events=[], previous=[], posting=[], summary="Awaiting investigation.")
                row = q("""INSERT INTO desk_jobs VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING id""",
                        key, digest, job["created"], mime, data, json.dumps(job)).fetchone()
                if not row:
                    duplicates.append(name)
                else:
                    accepted.append(key)
        self.wake.set()
        return dict(accepted=accepted, duplicates=duplicates, invalid=invalid)

    def save(self, job):
        with self.store.transaction() as q:
            put(q, job)

    async def worker(self):
        while True:
            await self.wake.wait()
            self.wake.clear()
            while True:
                with self.store.transaction() as q:
                    todo = [j for j in jobs(q) if j["status"] in PENDING]
                if not todo:
                    break
                job = next((j for j in todo if j["status"] == "authorised"), todo[0])
                posting = job["status"] == "authorised"
                try:
                    if posting:
                        await self.post(job)
                    else:
                        await self.investigate(job)
                except Exception as exc:
                    message = str(exc) if isinstance(exc, (ERPError, extract.DocumentError)) else (
                        "Service unavailable. Check the connection and retry." if isinstance(exc, httpx.HTTPError)
                        else "Unable to verify this document. Inspect its source and retry.")
                    job.update(status="unconfirmed" if posting else "failed", summary=message)
                    self.save(job)
                if not posting and job["summary"].startswith("Gemini quota"):
                    # An exhausted project quota applies to the remaining queued model calls too.
                    with self.store.transaction() as q:
                        for other in jobs(q):
                            if other["status"] == "queued" and other["mode"] != "rules":
                                other.update(status="failed", summary="Gemini quota reached. Retry after the reset.")
                                put(q, other)

    async def investigate(self, job):
        job.update(status="reading", summary="Reading the invoice.")
        self.save(job)
        if job.get("doc"):
            doc = Invoice(**job["doc"])
        else:
            with self.store.transaction() as q:
                source = q("SELECT source,mime FROM desk_jobs WHERE id=?", job["id"]).fetchone()
            reader = extract.gemini if job["mode"] == "vision" else extract.local
            if job["mode"] != "rules" and not configured():
                raise ERPError("Gemini unavailable. Check the local configuration.")
            raw = await asyncio.to_thread(reader, bytes(source["source"]), source["mime"])
            doc = clean(raw)
            job.update(doc=doc.model_dump(), raw=raw.model_dump())
        with self.store.transaction() as q:
            records, rev = books(q), revision(q)
        job.update(status="investigating", summary="Checking purchasing evidence.")
        self.save(job)

        def progress(event):
            job["events"].append(event)
            self.save(job)

        if job["mode"] == "rules":
            supplier = records.supplier(doc)
            ledger = await self.erp.lookup(supplier, doc, records) if supplier else None
            if ledger:
                progress(dict(type="evidence", entry=dict(tool="ledger", id="R1", data=ledger)))
            result = reconcile(doc, records, ledger=ledger)
            summary = explanation(result)
        else:
            report = await examine(doc, records, self.erp, progress)
            job["trace"] = report
            result, summary = report["decision"], report["summary"]
        if result is None:
            status = "failed"
        elif result["ready"]:
            status = "ready"
        elif result["issue"] in {"supplier", "no supporting order", "missing receipt", "short delivery"}:
            status = "waiting"
        else:
            status = "hold"
        if result and not result["ready"]:
            summary = finding(doc, result, records, summary)
        job.update(status=status, decision=result, summary=summary)
        with self.store.transaction() as q:
            if rev != revision(q) and records.scope(doc) != books(q).scope(doc):
                restart(job)
            elif status == "ready":
                # A second rendition may hash differently but carry the same business identity.
                for prior in jobs(q):
                    if prior["id"] == job["id"] or prior["status"] == "rejected" or not prior.get("doc"):
                        continue
                    other = Invoice(**prior["doc"])
                    if (identifier(other.number) == identifier(doc.number)
                            and records.supplier(other) == records.supplier(doc)):
                        job.update(status="hold", summary="Another file in the inbox uses this supplier and invoice number.")
                        break
            put(q, job)

    async def act(self, key, action):
        async with self.mutations:
            with self.store.transaction() as q:
                job = read(q, key)
                records = books(q)
            status = job["status"]
            if action.action == "local":
                if (status != "failed" or job["mode"] == "rules" or job["run"] != action.run
                        or not job.get("doc")):
                    raise HTTPException(409, "Local recovery needs a failed investigation with a saved transcription.")
                restart(job)
                job["mode"] = "rules"
            elif action.action == "retry":
                if status == "unconfirmed":
                    job.update(status="authorised", summary="Checking the previous submission.")
                elif status in RETRY:
                    restart(job)
                else:
                    raise HTTPException(409, "This document cannot be retried.")
            elif (not action.note.strip() or len(action.note.strip()) < 3 or action.run != job["run"]
                  or status not in RETRY | {"ready"}):
                raise HTTPException(409, "Refresh the decision and give a review note.")
            elif action.action == "reject":
                job.update(status="rejected", note=action.note, reviewed=now(), summary="Rejected by reviewer.")
            else:
                if status != "ready" or not job["decision"]["ready"] or action.confirmation != job["doc"]["number"]:
                    raise HTTPException(409, "Only a verified bill with the matching number can be approved.")
                doc = Invoice(**job["doc"])
                if doc.currency != "INR":
                    raise HTTPException(409, "Foreign currency posting requires a verified exchange rate.")
                try:
                    ledger = await self.erp.lookup(records.supplier(doc), doc, records)
                except (ERPError, httpx.HTTPError) as exc:
                    raise HTTPException(503, "Could not recheck Odoo. No approval recorded.") from exc
                result = reconcile(doc, records, ledger=ledger)
                if not result["ready"] or result["order"] != job["decision"]["order"]:
                    restart(job)
                    self.save(job)
                    self.wake.set()
                    raise HTTPException(409, "Evidence changed. Rechecking the bill.")
                records.history.append(allocation(doc, result["order"]))
                job.update(status="authorised", note=action.note, reviewed=now(), summary="Approved for Odoo.")
                with self.store.transaction() as q:
                    commit_books(q, records)
                    put(q, job)
                    for other in jobs(q):
                        if (other["status"] == "ready" and other["decision"]["vendor"] == result["vendor"]):
                            restart(other)
                            put(q, other)
                self.wake.set()
                return job
            self.save(job)
            self.wake.set()
            return job

    async def post(self, job):
        job.update(status="posting", summary="Verifying the bill in Odoo.")
        self.save(job)
        with self.store.transaction() as q:
            records = books(q)
        doc = Invoice(**job["doc"])
        order = next(o for o in records.orders if o.id == job["decision"]["order"])
        proof = await self.erp.submit(records.supplier(doc), doc, order, job["posting"])
        job.update(status="posted", proof=proof, posted=now(), summary="Posted and balanced in Odoo.")
        self.save(job)


def routes(app, desk):
    @app.get("/api/desk")
    def state():
        return desk.state()

    @app.get("/api/desk/example")
    def example():
        return FileResponse(SAMPLES / "records.json", filename="records.json")

    @app.post("/api/desk/records")
    async def records(file: UploadFile):
        try:
            data = json.loads(await file.read())
        except (ValueError, RecursionError) as exc:
            raise HTTPException(422, "Choose a valid JSON record export.") from exc
        await desk.update_records(data)
        return {"saved": True}

    @app.post("/api/desk/batch")
    async def batch(files: list[UploadFile] = File(), mode: Literal["agent","vision","rules"] = Form()):
        return await desk.enqueue([(f.filename or "Invoice", await f.read()) for f in files], mode)

    @app.post("/api/desk/demo")
    async def demo(mode: Literal["agent","rules"] = Form()):
        if not desk.state()["records"].vendors:
            await desk.update_records(json.loads((SAMPLES / "records.json").read_text()))
        elif not any(v.id == "SUP-751" for v in desk.state()["records"].vendors):
            raise HTTPException(409, "Use a fresh sandbox for the built-in demo.")
        files = sorted(SAMPLES.glob("*.pdf"), key=lambda p: ["021", "388", "755", "122"].index(p.stem[-3:]))
        return await desk.enqueue([(p.name, p.read_bytes()) for p in files], mode)

    @app.post("/api/desk/{key}/action")
    async def decide(key: str, action: Action):
        return await desk.act(key, action)

    @app.get("/api/desk/{key}/preview")
    def preview(key: str, page: int = 1):
        with desk.store.transaction() as q:
            row = q("SELECT mime,source FROM desk_jobs WHERE id=?", key).fetchone()
        if not row:
            raise HTTPException(404, "No document.")
        data, count = extract.preview(bytes(row["source"]), row["mime"], page)
        return Response(data, media_type="image/jpeg", headers={"X-Pages": str(count)})
