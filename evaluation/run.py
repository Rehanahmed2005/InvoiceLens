"""Exercise the readers from bytes and the API from uploads. No network without --gemini."""
import argparse
import csv
import json
import os
import platform
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from PIL import Image, ImageFilter, __version__ as pillow_version
from pypdfium2.version import PDFIUM_INFO, PYPDFIUM_INFO
from reportlab import Version as reportlab_version

from lens.app import create_app
from lens.investigate import configured
from lens.checks import Invoice, Order, check, identifier, normalize, vendor
from lens.extract import DocumentError, MODEL, gemini, inspect, local
from .fixtures import case, render

# Include two-error invoices, clean controls and shuffled lines in each format.
CASES = [(), ("price",), ("qty",), (), ("tax",), ("extension",), ("missing",),
         (), ("supplier",), ("total",), ("description",), ("price", "qty"),
         ("unexpected",), ("subtotal", "date"), (), ("currency",)]
KINDS = ["pdf", "png", "jpg"]
HEADER = ["supplier", "number", "po", "date", "currency", "subtotal", "tax", "total"]
ITEM = ["sku", "description", "qty", "price", "amount"]


def corpus(n):
    errors = CASES[n % len(CASES)]
    kind = KINDS[(n // len(CASES)) % 3]
    order, doc = case(24 + n, errors, messy=True)
    data = render(doc, 1 + n % 7, kind)
    stress = "native"
    if n >= 48 and kind != "pdf":
        # Frozen second series, kept separate from the scans used to tune the reader.
        im = Image.open(BytesIO(data)).convert("L")
        angle = [-0.42, 0.6, -0.75, 0.12][n % 4]
        width = [1440, 960, 1140, 1320][(n // 4) % 4]
        shift = (2, 1) if n % 5 == 0 else (0, 0)
        stress = f"rotation {angle}, shift {shift}, width {width}"
        im = im.rotate(angle, Image.Resampling.BICUBIC, translate=shift, fillcolor=255)
        im = im.resize((width, width * 4 // 3))
        output = BytesIO()
        im.save(output, "PNG" if kind == "png" else "JPEG", quality=55)
        data = output.getvalue()
    elif kind != "pdf" and n % 4 in (1, 3):
        # Simulate a low-resolution copy or a slightly skewed phone scan.
        im = Image.open(BytesIO(data)).convert("L")
        if n % 4 == 1:
            stress = "downsample"
            im = im.resize((1200, 1600)).filter(ImageFilter.GaussianBlur(0.45))
        else:
            stress = "skew"
            im = im.rotate(0.25, Image.Resampling.BICUBIC, fillcolor=255)
        output = BytesIO()
        im.save(output, "PNG" if kind == "png" else "JPEG", quality=60)
        data = output.getvalue()
    return errors, order, doc, data, kind, stress


def flatten(doc):
    flat = {k: doc[k] for k in HEADER}
    flat["supplier"] = vendor(flat["supplier"])
    for k in ("number", "po"):
        flat[k] = identifier(flat[k])
    for i, line in enumerate(doc["lines"]):
        for k in ITEM:
            flat[f"{i + 1}.{k}"] = line[k]
    return flat


def evaluate(n, reader, export=None):
    errors, order, doc, data, kind, stress = corpus(n)
    name = f"case-{n + 1:02}.{kind}"
    if export:
        (export / name).write_bytes(data)
    expected, actual, failure = flatten(doc), {}, None
    po = Order(**order)
    expected_locations = {(x["code"], x["row"]) for x in check(Invoice(**doc), po)}
    with_truth = {code for code, _ in expected_locations}
    flags, matches = set(), set()
    observations, findings = None, []
    try:
        invoice = normalize(reader(data, inspect(data)))
        observations = invoice.model_dump()
        actual = flatten(observations)
        findings = check(invoice, po)
        flags = {x["code"] for x in findings}
        matches = {code for code, row in expected_locations if code in errors
                   and any(f["code"] == code and f["row"] == row for f in findings)}
    except DocumentError as err:
        failure = str(err)
    if export:
        record = dict(order=order, expected=doc, observed=observations, planted=errors,
                      findings=findings, read_error=failure)
        (export / f"case-{n + 1:02}.json").write_text(json.dumps(record, indent=2) + "\n")
    misses = {k: [expected.get(k), actual.get(k)] for k in sorted(actual.keys() | expected.keys())
              if actual.get(k) != expected.get(k)}
    return dict(file=name, stress=stress, planted=errors, found=sorted(flags),
                caught=len(matches), rule_hits=len(set(errors) & with_truth),
                unreadable=failure, fields=len(actual.keys() | expected.keys()), errors=misses)


def replay():
    # Separate suite so that OCR failures cannot inflate the submission score.
    orders = [Order(**case(i)[0]) for i in range(30)]
    with TemporaryDirectory() as folder:
        url = f"sqlite:///{folder}/ledger.db"
        with TestClient(create_app(url, seed=False, purchase_orders=orders)) as client:
            def upload(data):
                r = client.post("/api/invoices", files={"file": ("invoice.pdf", data)})
                r.raise_for_status()
                return r.json()

            expected, blocked, repeats = set(), 0, 0
            for i in range(len(orders)):
                doc = case(i)[1]
                expected.add(doc["number"])
                file = render(doc)
                first = upload(file)
                for duplicate in (file, render(doc, 2)):
                    result = upload(duplicate)
                    blocked += int(result["duplicate"] and result["id"] == first["id"])
                for _ in range(2):
                    reply = client.post(f"/api/invoices/{first['id']}/send")
                    reply.raise_for_status()
                    repeats += int(not reply.json()["created_new"])
            bills = client.get("/api/workspace").json()["bills"]
            numbers = {x["number"] for x in bills}
            return dict(expected=len(expected), posted=len(numbers & expected), duplicates=len(bills) - len(numbers),
                        duplicate_uploads_blocked=blocked, repeated_sends_reused=repeats, attempts=len(orders) * 2)


def summarize(rows):
    fields = sum(x["fields"] for x in rows)
    correct = fields - sum(len(x["errors"]) for x in rows)
    return dict(invoices=len(rows), fields=fields, correct=correct, accuracy=round(100 * correct / fields, 2),
                planted=sum(len(x["planted"]) for x in rows), caught=sum(x["caught"] for x in rows),
                rule_hits=sum(x["rule_hits"] for x in rows),
                controls=sum(not x["planted"] for x in rows),
                false_holds=sum(not x["planted"] and bool(x["found"] or x["unreadable"]) for x in rows),
                unsafe=sum(bool(x["planted"]) and not x["found"] and not x["unreadable"] for x in rows),
                unreadable=sum(bool(x["unreadable"]) for x in rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gemini", action="store_true", help="Send the synthetic documents to the configured model")
    p.add_argument("--limit", type=int, choices=range(1, 97))
    p.add_argument("--export", type=Path, help="Also save source documents, expected values and a blank human audit CSV")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.gemini and not configured():
        p.error("Confirm free-tier use in .env with billing disabled before using Gemini.")
    if args.export:
        args.export.mkdir(parents=True, exist_ok=True)
        if any(args.export.iterdir()):
            p.error("Use a new or empty export directory to protect existing audit records.")
    limit = args.limit or (3 if args.gemini else 96)
    output = args.output or Path(".local/gemini.json" if args.gemini else ".local/results.json")
    output.parent.mkdir(exist_ok=True, parents=True)
    rows = []
    # Interleave formats so even a three-document Gemini smoke run reads one of each.
    for step in range(limit):
        n = 48 * (step // 48) + (step % 48) // 3 + 16 * (step % 3)
        row = evaluate(n, gemini if args.gemini else local, args.export)
        rows.append(row)
        if args.gemini and row["unreadable"]:
            break
    if args.export:
        with (args.export / "audit.csv").open("x", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["file", "reviewer", "checked_on", "fields_verified", "decision_verified", "notes"])
            writer.writerows([[x["file"], "", "", "", "", ""] for x in rows])
    summary = summarize(rows)
    summary.update(reader=os.getenv("GEMINI_MODEL", MODEL) if args.gemini else "Local",
                   formats={k: summarize([x for x in rows if x["file"].endswith(k)])
                            for k in KINDS if any(x["file"].endswith(k) for x in rows)})
    if len(rows) > 48:
        summary["development"] = summarize(rows[:48])
        summary["holdout"] = summarize(rows[48:])
    if not args.gemini:
        summary["ledger"] = replay()
    versions = dict(python=platform.python_version(), pillow=pillow_version,
                    pypdfium2=str(PYPDFIUM_INFO), pdfium=str(PDFIUM_INFO), reportlab=reportlab_version)
    output.write_text(json.dumps({"summary": summary, "versions": versions, "cases": rows}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print(f"Saved {output}")
    if len(rows) < limit:
        raise SystemExit("Stopped after an API error. The report contains only attempted files.")


if __name__ == "__main__":
    main()
