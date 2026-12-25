"""Synthetic vendor invoices. Ground truth is calculated in integer paise, independently of the checker."""
import json
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdf
from reportlab.pdfgen.canvas import Canvas

SUPPLIERS = [
    ("Meridian Office", "M", "Ergonomic chair|Monitor arm|Cable tray|Desk mat|Task lamp"),
    ("Forma Studio", "F", "Walnut desk|Oak shelf|Cork board|Stool|Desk screen"),
    ("Arc Lighting", "A", "Pendant light|Light strip|LED bulb|Light panel|Dimmer"),
    ("Northstar Tech", "N", "USB hub|Ethernet cable|Webcam|Keyboard|Laptop stand"),
    ("Paper & Co", "P", "Sketchbook|Letterhead pack|Card stock|Kraft box|Art paper"),
    ("Kora Textiles", "K", "Roller blind|Linen cushion|Rug|Wall felt|Curtain rail"),
    ("Prism Print", "R", "Vinyl banner|Acrylic sign|Wall decal|A5 booklet|Flyers"),
    ("Terra Works", "T", "Ceramic planter|Clay bowl|Flower pot|Porcelain vase|Tray"),
    ("Axis Supply", "X", "Storage rack|Filing unit|Locker|Drawer liner|Shelf bracket"),
    ("Sona Ceramics", "S", "Glazed tile|Stone slab|Tile adhesive|Grout box|Sealer"),
    ("Loop Audio", "L", "Studio mic|Headphones|Mixer|Mic stand|Audio cable"),
    ("Origo Labs", "O", "Work bench|Steel clamp|Tool rack|Safety screen|Dust filter"),
]
SCENARIOS = [("price", "qty"), (), ("tax",), (), ("qty",), (), ("supplier",), (), (), ()]
ACCENTS = ["#184f4a", "#963915", "#2e497f"]


def value(paise):
    return f"{paise // 100}.{paise % 100:02}"


def cents(amount):
    return int(amount.replace(".", ""))


def case(n, errors=(), *, messy=False):
    name, mark, catalogue = SUPPLIERS[n % len(SUPPLIERS)]
    if messy and n % 4 == 2:
        name += " Private Limited"
    po = f"PO-{4821 - n}"
    day = date(2026, 12, 18) - timedelta(days=n % 18)
    lines = []
    for i, desc in enumerate(catalogue.split("|")[:5 - n % 3]):
        qty = [8, 12, 10, 16, 6][i] + n % 5
        rate = [4850, 1650, 480, 650, 1250][i] * 100 + 2355 * n
        lines.append(dict(sku=f"{mark}{103 + i * 8}", description=desc, qty=str(qty),
                          price=value(rate), amount=value(qty * rate)))
    order = dict(po=po, supplier=name, currency="INR", date=(day - timedelta(days=6)).isoformat(),
                 lines=lines, tax_rate="18")
    billed = [line.copy() for line in lines]
    if "price" in errors:
        billed[0]["price"] = value(cents(billed[0]["price"]) + 40000)
    if "qty" in errors:
        billed[2]["qty"] = str(int(billed[2]["qty"]) + 2)
    if "missing" in errors:
        billed.pop(1)
    if "unexpected" in errors:
        billed.append(dict(sku="Z902", description="Delivery", qty="1", price="300.00", amount="300.00"))
    if "description" in errors:
        billed[1]["description"] = "Replacement parts"
    for item in billed:
        item["amount"] = value(int(item["qty"]) * cents(item["price"]))
    if "extension" in errors:
        billed[1]["amount"] = value(cents(billed[1]["amount"]) + 25000)
    if messy and n % 2:
        billed.reverse()
    sub = sum(cents(i["amount"]) for i in billed) + (15500 if "subtotal" in errors else 0)
    tax = (sub * 18 + 50) // 100 + (45000 if "tax" in errors else 0)
    doc = dict(supplier="Kora Goods" if "supplier" in errors else name,
               number=f"INV-{1048 - n}", po="PO-0000" if "order" in errors else po,
               currency="USD" if "currency" in errors else "INR",
               date=(day - timedelta(days=30) if "date" in errors else day).isoformat(),
               subtotal=value(sub), tax=value(tax), total=value(sub + tax + (3900 if "total" in errors else 0)),
               lines=billed)
    return order, doc


def render(doc, style=0, kind="pdf"):
    """Two header arrangements and a fixed-pitch carbon-copy variant for scan tests."""
    stream = BytesIO()
    c = Canvas(stream, pagesize=(600, 800), invariant=1, pageCompression=1)
    c.setTitle(doc["number"])
    ink, accent = "#172534", ACCENTS[style % 3]

    def text(x, y, label, size=10, color=ink, font="Helvetica"):
        c.setFillColor(color)
        c.setFont(font, size)
        c.drawString(x, 800 - y, label)

    def band(y, h, color):
        c.setFillColor(color)
        c.rect(36, 800 - y - h, 528, h, fill=1, stroke=0)

    def number(raw):
        return f"{cents(raw) // 100:,}.{raw[-2:]}" if style % 3 else raw

    band(36, 4, accent)
    text(42, 82, doc["supplier"].split(" Private")[0], 22, accent, "Helvetica-Bold")
    text(434, 82, "Tax invoice", 20, ink, "Helvetica-Bold")
    text(42, 104, "17 Residency Road, Bengaluru 560025", 10)
    text(42, 120, "Accounts  /  billing@vendor.example", 10)
    text(42, 162, "Bill to", 10, accent, "Helvetica-Bold")
    text(42, 180, "Form & Field Design Studio", 13, ink, "Helvetica-Bold")
    text(42, 196, "Indiranagar, Bengaluru 560038", 10)
    text(390, 162, "Payment terms", 10, accent, "Helvetica-Bold")
    text(390, 182, "Net 30 days", 12)
    band(218, 1, "#cad1d9")
    when = date.fromisoformat(doc["date"])
    display = when.strftime(["%Y-%m-%d", "%d %b %Y", "%d/%m/%Y", "%d-%m-%Y"][style % 4])
    supplier = doc["supplier"].replace("Private Limited", "Pvt. Ltd.")
    if style % 2:
        supplier = supplier.upper().replace(" ", "  ")
    labels = [f"Supplier: {supplier}", f"Invoice no: {doc['number']}", f"Purchase order: {doc['po']}",
              f"Date: {display}", f"Currency: {doc['currency']}"]
    if style % 3 == 1:
        labels[1], labels[3] = labels[3], labels[1]
    for i, label in enumerate(labels):
        text(42, 240 + i * 18, label, font="Courier")
    band(330, 30, accent)
    text(42, 349, f"{'SKU':<9}{'Description':<28}{'Qty':>6}{'Unit price':>20}{'Amount':>21}",
         10, "#ffffff", "Courier-Bold")
    for i, line in enumerate(doc["lines"]):
        y = 384 + i * 30
        row = (f"{line['sku']:<9}{line['description']:<28}{line['qty']:>6}"
               f"{number(line['price']):>20}{number(line['amount']):>21}")
        text(42, y, row, font="Courier")
        band(y + 9, 0.5, "#dce1e6")
    band(634, 32, "#e7efef")
    for i, (name, field) in enumerate([("Subtotal", "subtotal"), ("Tax", "tax"), ("Total", "total")]):
        amount = number(doc[field])
        if style % 2:
            amount = f"{doc['currency']} {amount}"
        text(42, 590 + 32 * i, f"{name + ':':<55}{amount:>29}", font="Courier")
    text(42, 705, "Please quote the invoice number with your remittance.", 10)
    text(42, 735, "Synthetic sample    /    No payment due", 9, accent)
    text(516, 735, "1 of 1", 9)
    c.showPage()
    c.save()
    if kind == "pdf":
        return stream.getvalue()
    with pdf.PdfDocument(stream.getvalue()) as source:
        im = source[0].render(scale=3).to_pil().convert("RGB")
        out = BytesIO()
        im.save(out, "JPEG" if kind == "jpg" else "PNG", quality=74)
        return out.getvalue()


def samples():
    dest = Path("samples")
    dest.mkdir(exist_ok=True)
    orders = [case(n)[0] for n in range(len(SUPPLIERS))]
    (dest / "orders.json").write_text(json.dumps(orders, indent=2) + "\n")
    for n, errors in enumerate(SCENARIOS + [("price",), ()]):
        _, doc = case(n, errors)
        ext = "png" if n == 11 else "pdf"
        (dest / f"{doc['number']}.{ext}").write_bytes(render(doc, n % 3, ext))
    missing = dict(case(10)[1], po="", number="INV-1051")
    alias = dict(case(11)[1], number="INV-1050")
    alias["lines"][0]["description"] = "Workbench"
    duplicate = dict(case(1)[1], number="INV-1049")
    for item in (missing, alias, duplicate):
        (dest / f"{item['number']}.pdf").write_bytes(render(item))


if __name__ == "__main__":
    samples()
