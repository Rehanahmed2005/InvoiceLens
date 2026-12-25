"""Run paired controls or fresh, resumable Gemini investigations. See PROTOCOL.md."""
import argparse
import asyncio
import hashlib
import json
import os
import statistics
import time
from pathlib import Path

from dotenv import load_dotenv

from lens.buyer import FUNCTIONS, SYSTEM, examine
from lens.checks import D, Order, check, identifier, money
from lens.extract import MODEL, DocumentError, local
from lens.investigate import configured
from lens.odoo import Odoo
from lens.threeway import Books, clean, reconcile
from .cases import PLAN, ROOT, fixture, pdf


def original(doc, books):
    o = next((o for o in books.orders if identifier(o.id) == identifier(doc.po)), None)
    po = None
    if o:
        po = Order(supplier=next(v.name for v in books.vendors if v.id == o.vendor),
                   po=o.id, date=o.date, currency=o.currency, tax_rate=o.tax,
                   lines=[dict(sku=i.sku, description=i.name, price=i.price, qty=i.qty,
                               amount=money(D(i.qty) * D(i.price))) for i in o.lines])
    issues = check(doc, po)
    return dict(issue=issues[0]["code"] if issues else "", ready=not issues,
                order=o.id if o else "", repairs=[])


def score(label, result):
    ready, positive = result["ready"], label["positive"]
    correct_route = ready == bool(label["reference"])
    correct = correct_route and (result["order"] == label["reference"] if ready else
                                 result["issue"] == label["cause"])
    failed = result["issue"] == "technical"
    flagged = bool(result["issue"] or result["repairs"]) and not (failed and positive)
    attempted = ready and positive and bool(result["repairs"])
    return dict(tp=int(positive and flagged), fp=int(not positive and flagged),
                positive=int(positive), repairable=int(label["repairable"]), hold=int(bool(label["cause"])),
                unsafe=int(ready and bool(label["cause"])), routing=int(correct_route),
                task=int(correct), resolved=int(attempted and correct and label["repairable"]),
                wrong=int(attempted and not correct), accepted=int(attempted),
                cause=int(positive and (result["issue"] == label["cause"] and bool(label["cause"])
                          or label["scenario"] in result["repairs"]
                          or (label["scenario"] in ("split without PO", "service contract")
                              and "missing reference" in result["repairs"] and correct))))


FAILURE = dict(issue="technical", order="", repairs=[], ready=False)


def ratio(n, d):
    return {"n": n, "d": d, "percent": round(100 * n / d, 2) if d else None}


def aggregate(rows, method):
    n = len(rows)
    def total(key):
        return sum(r[method]["score"][key] for r in rows)
    tp, fp, pos = total("tp"), total("fp"), total("positive")
    out = dict(precision=ratio(tp, tp + fp), recall=ratio(tp, pos), false_positive=ratio(fp, n - pos),
               cause=ratio(total("cause"), pos), resolution=ratio(total("resolved"), pos),
               repairable=ratio(total("resolved"), total("repairable")),
               wrong=ratio(total("wrong"), total("accepted")), unsafe=ratio(total("unsafe"), total("hold")),
               routing=ratio(total("routing"), n), task=ratio(total("task"), n))
    if method == "original":
        # Old findings use a different taxonomy. Restrict comparison to detection and routing.
        for field in ("cause", "task"):
            del out[field]
    if method == "live":
        reports = [r["live"]["trace"] for r in rows]
        calls = sum(len(t["evidence"]) for t in reports)
        needed = sum(len(r["label"]["tools"]) for r in rows)
        covered = sum(len(set(r["label"]["tools"]) & {e["tool"] for e in r["live"]["trace"]["evidence"]})
                      for r in rows)
        out.update(coverage=ratio(covered, needed), extra=ratio(calls - covered, calls),
                   finish=ratio(sum(t["outcome"] != "stopped" for t in reports), n),
                   requests=sum(t["turns"] for t in reports), evidence_calls=calls,
                   latency_ms=[t["elapsed_ms"] for t in reports],
                   median_ms=statistics.median(t["elapsed_ms"] for t in reports))
    return out


async def one(split, index, label, erp):
    case = fixture(split, index)
    content = pdf(case)
    assert hashlib.sha256(content).hexdigest() == label["pdf_sha256"]
    assert hashlib.sha256(json.dumps(case["records"], sort_keys=True).encode()).hexdigest() == label["data_sha256"]
    assert case["label"] == {k: label[k] for k in case["label"]}
    row = dict(index=index, label=case["label"])
    books = Books(**case["records"])
    try:
        doc = clean(local(content, "application/pdf"))
    except DocumentError:
        doc = None
    ledger = {"matches": case["external"], "source": "synthetic fixture"}
    if erp and doc:
        await erp.provision(books.vendors)
        if case["external"]:
            # Seed the pre-existing, authorised historical bill before *either* arm.
            await erp.submit(books.vendors[0], doc, books.orders[0], [])
        ledger = await erp.lookup(books.supplier(doc), doc, books)
        row["control_ledger"] = ledger
    for method in ("original", "direct", "search"):
        if not doc:
            result = FAILURE
        elif method == "original":
            result = original(doc, books)
        else:
            result = reconcile(doc, books, direct=method == "direct", ledger=ledger)
        row[method] = dict(result=result, score=score(row["label"], result))
    if erp:
        trace = await examine(doc, books, erp, transient_retries=2 if split == "confirm" else 1) if doc else dict(summary="Unreadable", outcome="stopped",
                                                                elapsed_ms=0, turns=0, evidence=[])
        result = trace.get("decision") or FAILURE
        row["live"] = dict(trace=trace, score=score(row["label"], result))
    return row


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".next")
    temp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        '},{"index":', '},\n{"index":') + "\n")
    temp.replace(path)


async def run(args):
    load_dotenv(ROOT / ".env")
    path, live = args.output, args.live
    if live and not configured():
        raise SystemExit("Live evaluation needs confirmed free-tier configuration.")
    labels = json.loads((ROOT / "evaluation/labels.json").read_text())[args.split]["cases"]
    if live:
        labels = labels[:len(PLAN)]
    meta = dict(split=args.split, mode="live" if live else "deterministic", planned=len(labels),
                model=os.getenv("GEMINI_MODEL", MODEL) if live else None,
                dataset=hashlib.sha256(json.dumps(labels).encode()).hexdigest())
    erp = Odoo() if live else None
    if live:
        meta["policy"] = hashlib.sha256((SYSTEM + json.dumps(FUNCTIONS)).encode()).hexdigest()
        if args.split == "confirm":
            meta["transient_retries"] = 2
    if path.exists() and live:
        data = json.loads(path.read_text())
        if data["config"] != meta:
            raise SystemExit("Configuration differs. Supply a new output path.")
    else:
        data = dict(config=meta, rows=[])
    rows = data["rows"]
    end = min(len(labels), len(rows) + args.limit)
    for i in range(len(rows), end):
        started = time.monotonic()
        row = await one(args.split, i, labels[i], erp)
        rows.append(row)
        methods = ["original", "direct", "search"] + (["live"] if live else [])
        data["summary"] = {m: aggregate(rows, m) for m in methods}
        if live:
            save(path, data)
            trace = row["live"]["trace"]
            print(i, row["label"]["scenario"], trace["outcome"], trace["turns"], trace["summary"], flush=True)
            if "quota" in trace["summary"].lower():
                break
            if i + 1 < end:
                # Pacing between benchmark cases only. Never simulate work in the app.
                await asyncio.sleep(max(0, trace["turns"] * args.spacing - (time.monotonic() - started)))
    if rows:
        save(path, data)
        for name, summary in data["summary"].items():
            print(name, {k: f"{v['n']}/{v['d']}" for k, v in summary.items() if isinstance(v, dict)})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--split", choices=("dev", "held", "confirm"), default="held")
    p.add_argument("--live", action="store_true")
    p.add_argument("--limit", type=int, default=1000)
    p.add_argument("--spacing", type=float, default=4.5)
    asyncio.run(run(p.parse_args()))
