"""Exercise native Odoo Community vendor bills in the isolated test company only."""
import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx

from lens.checks import identifier
from lens.extract import local
from lens.odoo import ERPError, Odoo, Transient
from lens.threeway import Books, clean, reconcile
from .cases import fixture, pdf

FAULTS = ["lost create", "lost post", "unreachable", "busy", "interrupted", "concurrent"] * 2 + ["normal"] * 4


class Interrupted(Exception):
    pass


class Probe(Odoo):
    """Only fault placement is simulated. All successful responses come from Odoo."""
    def __init__(self, fault, barrier=None):
        super().__init__()
        self.fault = fault
        self.barrier = barrier
        self.observed = []

    async def call(self, model, method, **kwargs):
        trigger = self.fault if model == "account.move" and not self.observed else ""
        if method == "create" and trigger == "unreachable":
            self.observed.append("Injected connection failure before create")
            raise httpx.ConnectError("offline")
        if method == "action_post" and trigger == "busy":
            self.observed.append("Injected transient API failure before post")
            raise Transient("busy")
        if method == "create" and trigger == "concurrent":
            self.observed.append("Both clients saw no existing bill before create")
            await asyncio.wait_for(self.barrier.wait(), 15)
        response = await super().call(model, method, **kwargs)
        if ((method == "create" and trigger in ("lost create", "interrupted"))
                or (method == "action_post" and trigger == "lost post")):
            self.observed.append(f"Odoo confirmed {method}. Confirmation withheld from submitter.")
            if trigger == "interrupted":
                raise Interrupted
            raise httpx.ReadTimeout("lost response")
        return response


async def run(path, offset):
    if path.exists():
        raise SystemExit("Choose a new result file to preserve earlier runs.")
    reader = Odoo()
    await reader.check_company()
    bad = Odoo()
    bad.config["token"] = "invalid"
    denied = False
    try:
        await bad.check_company()
    except ERPError as exc:
        denied = "denied" in str(exc)
    rows = []
    report = dict(erp="Odoo Community 19.0 JSON-2", database=reader.config["db"], offset=offset,
                  authorisation="synthetic pre-authorised fixtures", bad_key_denied=denied, rows=rows)
    cases = []
    for i, fault in enumerate(FAULTS):
        case = fixture("journal", i + offset, "intact")
        books, doc = Books(**case["records"]), clean(local(pdf(case), "application/pdf"))
        assert reconcile(doc, books)["ready"]
        supplier, order = books.vendors[0], books.orders[0]
        await reader.provision([supplier])
        partner = await reader.partner(supplier)
        if await reader.moves(partner):
            raise SystemExit("Previously used vendor. Start a fresh ERP or choose a new --offset.")
        cases.append((supplier, doc, order, partner))
    for fault, (supplier, doc, order, partner) in zip(FAULTS, cases):
        started = time.monotonic()
        events = []
        barrier = asyncio.Barrier(2)
        clients = [Probe(fault, barrier)]
        row = dict(number=doc.number, key=supplier.id + ":" + identifier(doc.number), fault=fault,
                   events=events, verified=False, excess=None, recovered=False)
        try:
            args = (supplier, doc, order)
            if fault == "concurrent":
                clients.append(Probe(fault, barrier))
                row["parallel"] = []
                results = await asyncio.gather(clients[0].submit(*args, events),
                                               clients[1].submit(*args, row["parallel"]), return_exceptions=True)
                row["converged"] = all(isinstance(r, dict) for r in results) and results[0] == results[1]
            else:
                try:
                    await clients[0].submit(*args, events)
                except Interrupted:
                    events.append("Submitter stopped. Restart with a new client.")
                    clients.append(Probe("normal"))
                    await clients[1].submit(*args, events)
            row["replay"] = await Odoo().submit(*args, events)
            moves = await reader.moves(partner)
            row["states"] = [[m["id"], m["ref"], m["state"], m["name"]] for m in moves]
            row["excess"] = max(0, len(moves) - 1)
            if len(moves) == 1:
                proof = await reader.verify(moves[0], doc, order, partner)
                row["verified"] = (moves[0]["lens_key"] == row["key"] and proof == row["replay"]
                                   and proof["state"] == "posted" and proof["payment"] == "not_paid")
            row["recovered"] = (row["verified"] and all(c.observed for c in clients[:1])
                                and row.get("converged", True))
        except (ERPError, httpx.HTTPError, TimeoutError) as exc:
            row["failure"] = type(exc).__name__
        row["observed"] = [event for c in clients for event in c.observed]
        row["elapsed_ms"] = round((time.monotonic() - started) * 1000)
        row["submit_requests"] = sum(c.requests for c in clients)
        rows.append(row)
        path.write_text(json.dumps(report, indent=2) + "\n")
        print(doc.number, fault, row["verified"], row.get("converged", ""), flush=True)
    mismatched = False
    supplier, doc, order, _ = cases[-1]
    try:
        await reader.submit(supplier, doc.model_copy(update={"total": "1.00"}), order, [])
    except ERPError:
        mismatched = True
    totals = dict(verified=sum(r["verified"] for r in rows), approvals=len(rows),
                  duplicate_entries=sum(r["excess"] for r in rows) if all(r["excess"] is not None for r in rows) else None,
                  recovered=sum(r["recovered"] for r in rows), faulted=sum(f != "normal" for f in FAULTS),
                  mismatch_refused=mismatched, invalid_key_refused=denied)
    report["summary"] = totals
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(totals)
    if (totals["verified"] != len(rows) or totals["duplicate_entries"] != 0
            or totals["recovered"] != totals["faulted"] or not denied or not mismatched):
        raise SystemExit("Integration check failed. Retain the result file.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--offset", type=int, default=0)
    args = p.parse_args()
    asyncio.run(run(args.output, args.offset))
