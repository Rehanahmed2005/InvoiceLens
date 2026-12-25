"""Oracle fixed by scenario construction. No imports from the product."""
import hashlib
import json
import random
from copy import deepcopy
from pathlib import Path

from .fixtures import render, value

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ("intact", "instalment", "foreign", "accepted service")
REPAIR = ("missing reference", "item alias", "supplier alias", "unknown reference", "service contract",
          "split without PO")
HOLD = ("price", "short delivery", "duplicate", "ambiguous", "missing receipt", "previous billing",
        "tax", "currency", "conflicting records", "product", "line math", "no supporting order",
        "supplier conflict", "quantity")
# Fixed order. One new supplier identity for every case.
PLAN = ("missing reference", "price", "instalment", "duplicate", "item alias", "short delivery",
        "service contract", "ambiguous", "supplier alias", "previous billing", "intact", "unknown reference",
        "missing receipt", "split without PO", "tax", "foreign", "currency", "accepted service",
        "conflicting records", "product", "line math", "no supporting order", "supplier conflict", "quantity")
assert set(PLAN) == set(CLEAN + REPAIR + HOLD)
SEEDS = {"dev": 514, "held": 837, "demo": 193, "journal": 427, "confirm": 629}
NAMES = {"held": ("Cedar", "Ravi", "Pelican", "Amber", "Maple", "Tamarind"),
         "confirm": ("Coastal", "Orbit", "Nila", "Redwood", "Aspen", "Pioneer"),
         "dev": ("Fern", "Lotus", "Banyan", "Clover", "Willow", "Birch"),
         "demo": ("Nilgiri", "Mango", "Konkan", "Pebble", "Copper", "Gulmohar"),
         "journal": ("Aquifer", "Olive", "Magnolia", "Lime", "Thyme", "Pine")}


def fixture(split, index, scenario=None):
    case = scenario or PLAN[index % len(PLAN)]
    seed = SEEDS[split]
    rng = random.Random(seed * 10000 + index)
    suffix = str(seed * 1000 + (index * 367 + 21) % 1000)
    code, num, vid = "PO-" + suffix, "AP-" + suffix, "V" + suffix
    stem = NAMES[split][index % 6] + " " + rng.choice(["Supply", "Works", "Systems", "Studio"])
    stem += " " + str(10 + index)
    supplier = dict(id=vid, name=stem + " Private Limited", aliases=[stem + " Co"])
    service = case in ("accepted service", "service contract", "no supporting order")
    if service:
        code = "SOW-" + suffix
    a = rng.choice([("Filter housing", "Housing type B"), ("Desk lamp", "Task light"),
                    ("Braided cable", "Cord 2m"), ("Alloy bracket", "Shelf support")])
    if service:
        a = ("Design hours", "Design consultancy")
    sku = {"held": "C", "dev": "P", "demo": "L", "journal": "B", "confirm": "A"}[split] + str(rng.randint(101, 899))
    n = rng.randint(5, 18)
    rate = rng.choice([0, 5, 12, 18])
    price = rng.randint(13000, 455000)
    currency = "USD" if case == "foreign" else "INR"
    lines = [dict(sku=sku, name=a[0], aliases=[a[1]], qty=str(n), price=value(price))]
    if not service and (index % 3 == 0 or split == "demo"):
        lines.append(dict(sku="K" + sku[1:], name="Fastener pack", qty="2", price="129.50"))
    order = dict(id=code, vendor=vid, date="2026-04-03", currency=currency, tax=str(rate),
                 kind="service" if service else "goods", lines=lines)
    prior = 2 if case in ("instalment", "split without PO", "previous billing") else 0
    billed = n - prior if case != "previous billing" else n
    if case in ("instalment", "split without PO"):
        billed -= 1
    if case == "quantity":
        billed += 2
    accepted = n - 1 if case in ("instalment", "split without PO", "short delivery") else n
    if case == "conflicting records":
        accepted += 1
    units = {i["sku"]: i["qty"] for i in lines}
    units[sku] = str(accepted)
    receipt = dict(id=("SA-" if service else "GR-") + suffix, order=code, date="2026-04-11", units=units)
    history = [dict(id="OLD-" + suffix, order=code, date="2026-04-12", units={sku: str(prior)})] if prior else []
    records = dict(vendors=[supplier], orders=[order], receipts=[receipt], history=history)
    if case == "missing receipt":
        records["receipts"] = []
    if case in ("ambiguous", "split without PO"):
        extra = "PO-9" + suffix
        records["orders"].append(dict(order, id=extra))
        records["receipts"].append(dict(receipt, id="GR-9" + suffix, order=extra,
                                        units=units if case == "ambiguous" else dict(units, **{sku: "1"})))
        rng.shuffle(records["orders"])
    if case == "no supporting order":
        records["orders"], records["receipts"] = [], []
    if case == "supplier conflict":
        records["vendors"].append(dict(id="VX" + suffix, name="Southwind " + suffix))
        order["vendor"] = "VX" + suffix
    blank = case in ("missing reference", "split without PO", "ambiguous", "service contract", "no supporting order")
    printed = "" if blank else "PO-8" + suffix if case == "unknown reference" else code
    doc = dict(supplier=supplier["aliases"][0] if case == "supplier alias" else supplier["name"],
               date="2026-04-15", number=num, po=printed,
               currency="EUR" if case == "currency" else currency, lines=[])
    subtotal = 0
    for i, item in enumerate(lines):
        q = billed if not i else 2
        p = (price + (1500 if case == "price" else 0)) if not i else 12950
        description = item["name"]
        if not i and case in ("item alias", "product"):
            description = a[1] if case == "item alias" else "Alternate assembly"
        amount = q * p + (77 if not i and case == "line math" else 0)
        doc["lines"].append(dict(sku=item["sku"], description=description,
                                 qty=str(q), price=value(p), amount=value(amount)))
        subtotal += amount
    tax = (subtotal * rate + 50) // 100 + (700 if case == "tax" else 0)
    doc.update(subtotal=value(subtotal), tax=value(tax), total=value(subtotal + tax))
    needed = {"orders", "acceptances", "history", "ledger"}
    if case == "supplier alias":
        needed.add("supplier")
    if case in ("price", "product", "currency", "tax", "quantity", "no supporting order", "supplier conflict"):
        needed = {"orders"}
    if case in ("missing receipt", "short delivery", "conflicting records", "ambiguous"):
        needed = {"orders", "acceptances"} | ({"history"} if case == "ambiguous" else set())
    if case == "previous billing":
        needed = {"orders", "history"}
    if case == "duplicate":
        needed = {"ledger"}
    if case == "line math":
        needed = set()
    label = dict(scenario=case, positive=case not in CLEAN, repairable=case in REPAIR,
                 reference="" if case in HOLD else code, cause=case if case in HOLD else "",
                 tools=sorted(needed))
    return dict(doc=doc, records=deepcopy(records), style=rng.randrange(12), label=label,
                external=[dict(number=num, order=code, state="posted", total=doc["total"])] if case == "duplicate" else [])


def pdf(case):
    return render(case["doc"], case["style"])


def generate():
    manifest = {}
    for split, count in (("dev", 24), ("held", 144), ("confirm", 24)):
        rows = []
        for index in range(count):
            case = fixture(split, index)
            rows.append(dict(index=index, **case["label"],
                             pdf_sha256=hashlib.sha256(pdf(case)).hexdigest(),
                             data_sha256=hashlib.sha256(json.dumps(case["records"], sort_keys=True).encode()).hexdigest()))
        manifest[split] = dict(seed=SEEDS[split], cases=rows)
    (ROOT / "evaluation/labels.json").write_text(json.dumps(manifest, separators=(",", ":")).replace("},{", "},\n{") + "\n")
    folder = ROOT / "samples/desk"
    folder.mkdir(exist_ok=True)
    records = {k: [] for k in ("vendors", "orders", "receipts", "history")}
    # Use separate reference series for an interviewer's live walkthrough.
    vendor_ids = ["SUP-751", "SUP-206", "SUP-327", "SUP-952"]
    order_ids = ["PO-5837", "PO-5932", "PO-6270", "PO-6104"]
    for i, scenario in enumerate(("missing reference", "short delivery", "split without PO", "missing receipt")):
        case = fixture("demo", i, scenario)
        exported = case["records"]
        exported["vendors"][0]["id"] = vendor_ids[i]
        for order in exported["orders"]:
            order["vendor"] = vendor_ids[i]
            order["id"] = "PO-6184" if order["id"].startswith("PO-9") else order_ids[i]
        for j, receipt in enumerate(exported["receipts"]):
            receipt.update(order="PO-6184" if j else order_ids[i], id=f"GR-{48051 + i * 32 + 13 * j}")
        for bill in exported["history"]:
            bill.update(order=order_ids[i], id="INV-7028")
        if case["doc"]["po"]:
            case["doc"]["po"] = order_ids[i]
        for key in records:
            records[key].extend(case["records"][key])
        (folder / (case["doc"]["number"] + ".pdf")).write_bytes(pdf(case))
    (folder / "records.json").write_text(json.dumps(records, indent=2) + "\n")
    late = fixture("demo", 3, "intact")["records"]["receipts"]
    late[0].update(order=order_ids[3], id="GR-48271")
    (folder / "acceptance.json").write_text(json.dumps(dict(receipts=late), indent=2) + "\n")


if __name__ == "__main__":
    generate()
