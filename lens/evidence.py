"""Read-only, invoice-scoped capabilities. No model-supplied SQL, URLs or invoice IDs."""
import json
from decimal import Decimal

import httpx

from . import extract
from .checks import Invoice, check, identifier, money, order_totals, space, vendor
from .store import ROOT

CATALOGUE = json.loads((ROOT / "samples/catalogue.json").read_text())
TOOLS = {
    "search_orders": ("Find orders for this supplier. Use when a reference is missing or unknown.", None),
    "compare_order": ("Recalculate lines, totals and tax against the printed PO or a search result.", "po"),
    "lookup_item": ("Check an invoice SKU against approved supplier names and aliases.", "sku"),
    "check_ledger": ("Look up related receipts in test accounting. Pass a PO, or empty string if unknown.", "po"),
    "inspect_source": ("Independently read the stored document with the local reader for conflicting or unclear fields.", None),
}


def same(a, b):
    return space(a).casefold() == space(b).casefold()


def alias_for(doc, line, target):
    return any(vendor(doc.supplier) == vendor(e["supplier"]) and identifier(line.sku) == identifier(e["sku"])
               and same(target.description, e["name"]) and any(same(line.description, a) for a in e["aliases"])
               for e in CATALOGUE)


class Evidence:
    def __init__(self, agent, item):
        self.agent, self.store = agent, agent.store
        self.id = item["id"]
        self.doc = Invoice.model_validate_json(item["document"])
        self.initial = json.loads(item["findings"])
        self.orders = self.store.supplier_orders(self.doc.supplier) if vendor(self.doc.supplier) else []
        self.printed = self.store.order(self.doc.po)
        self.seen = {identifier(self.doc.po)} if self.printed else set()
        self.entries = []

    def candidates(self):
        return [o for o in self.orders if not check(self.doc.model_copy(update={"po": o.po}), o)]

    def args(self, name, args):
        """Reject unauthorized identifiers before recording model-supplied data."""
        if name not in TOOLS or not isinstance(args, dict):
            raise ValueError("Unknown tool")
        key = TOOLS[name][1]
        if set(args) != ({key} if key else set()):
            raise ValueError("Invalid arguments")
        if not key:
            return {}
        value = args[key]
        if not isinstance(value, str) or len(value) > 200:
            raise ValueError("Invalid identifier")
        if key == "sku":
            values = [line.sku for line in self.doc.lines if line.sku]
        else:
            values = [o.po for o in self.orders if identifier(o.po) in self.seen]
            if self.doc.po:
                values.append(self.doc.po)
            if name == "check_ledger" and value == "":
                return {"po": ""}
        for allowed in values:
            if identifier(value) == identifier(allowed):
                return {key: allowed}
        raise ValueError("Out-of-scope identifier")

    async def run(self, name, args):
        args = self.args(name, args)
        summary, facts = await getattr(self, name)(**args)
        entry = dict(id=f"E{len(self.entries)+1}", name=name, args=args, summary=summary, facts=facts)
        self.entries.append(entry)
        return entry

    async def search_orders(self):
        skus = {identifier(l.sku) for l in self.doc.lines}
        rows = []
        for order in self.orders:
            overlap = len(skus.intersection(identifier(l.sku) for l in order.lines))
            rows.append(dict(po=order.po, date=order.date, total=order_totals(order)["total"],
                             shared_skus=overlap, items=len(order.lines)))
        rows.sort(key=lambda row: (-row["shared_skus"], row["total"] != self.doc.total, row["po"]))
        self.seen.update(identifier(r["po"]) for r in rows[:8])
        return ("One supplier order found." if len(rows) == 1 else f"{len(rows)} supplier orders found." if rows
                else "No orders for this supplier."), {
            "orders": rows[:8], "truncated": len(rows) > 8}

    async def compare_order(self, po):
        order = self.store.order(po)
        if not order or vendor(self.doc.supplier) != vendor(order.supplier):
            return "The reference does not identify an order for this supplier.", {"unavailable": True}
        doc = self.doc if self.doc.po else self.doc.model_copy(update={"po": order.po})
        findings = check(doc, order)
        totals = order_totals(order)
        facts = dict(po=order.po, order_total=totals["total"], invoice_total=doc.total,
                     tax_rate=order.tax_rate, line_count=len(order.lines),
                     findings=[f["code"] for f in findings], differences=[])
        for f in findings[:12]:
            if f["row"] is None:
                continue
            line = doc.lines[f["row"]]
            want = next((x for x in order.lines if identifier(x.sku) == identifier(line.sku)), None)
            key = f["code"]
            diff = dict(sku=line.sku, field=key)
            if want and key in ("description", "price", "qty"):
                diff.update(invoice=getattr(line, key), order=getattr(want, key))
            facts["differences"].append(diff)
        summary = f"{order.po} matches all {len(order.lines)} lines and totals."
        if findings:
            summary = f"{order.po} · {len(findings)} " + ("difference." if len(findings) == 1 else "differences.")
            if doc.total and doc.currency == order.currency:
                delta = Decimal(doc.total) - Decimal(totals["total"])
                facts["difference"] = money(delta)
                if delta:
                    summary += f" ₹{abs(delta):,.2f} {'above' if delta > 0 else 'below'} the order."
        return summary, facts

    async def lookup_item(self, sku):
        matches = [x for x in CATALOGUE if vendor(x["supplier"]) == vendor(self.doc.supplier)
                   and identifier(x["sku"]) == identifier(sku)]
        line = next(l for l in self.doc.lines if l.sku == sku)
        accepted = any(same(line.description, a) for x in matches for a in x["aliases"])
        text = "Approved alternate name" if accepted else "No approved alias for this wording"
        return f"{sku} · {text}.", dict(sku=sku, printed=line.description, approved_alias=accepted,
                                       catalogue=matches)

    async def check_ledger(self, po):
        transport = httpx.ASGITransport(app=self.agent.accounting)
        async with httpx.AsyncClient(transport=transport, base_url="http://accounting.test") as client:
            response = await client.get(f"/history/{self.id}", params={"po": po})
            response.raise_for_status()
            matches = response.json()["matches"]
        summary = ("No related receipts in test accounting." if not matches else
                   f"Found {matches[0]['number']} · receipt {matches[0]['receipt']}.")
        return summary, dict(po=po, matches=matches)

    async def inspect_source(self):
        source = self.store.source(self.id)
        try:
            from .checks import normalize
            copy = normalize(extract.local(bytes(source["source"]), source["mime"]))
        except extract.DocumentError:
            return "The local reader could not verify this layout.", {"readable": False}
        changes = [field for field in type(copy).model_fields if getattr(copy, field) != getattr(self.doc, field)]
        clear = not changes and not copy.uncertain
        message = "Local read agrees with the stored fields." if clear else "The source still needs a person to verify it."
        return message, dict(readable=True, differences=changes, warnings=copy.uncertain, po=copy.po,
                             subtotal=copy.subtotal, tax=copy.tax, total=copy.total)

    def verify(self, outcome, po, refs):
        """Independently verify the requested outcome, including any evidence the model ignored."""
        selected = [e for e in self.entries if e["id"] in refs]
        if not selected or len(selected) != len(refs):
            raise ValueError("Unknown citation")
        by_tool = {e["name"] for e in selected}
        receipts = [e for e in self.entries if e["name"] == "check_ledger" and e["facts"]["matches"]]
        if receipts:
            if outcome != "duplicate" or not any(e in selected for e in receipts):
                raise ValueError("Unresolved accounting evidence")
            return receipts[0]["summary"] + " Hold this invoice for a duplicate check."
        if outcome == "review":
            reason = " ".join(f["message"] for f in self.initial if f["code"] not in ("pending", "order"))
            if not self.doc.po and len(self.candidates()) > 1 and "search_orders" in by_tool:
                reason = "More than one complete order fits this invoice. Confirm the reference with the supplier."
            if not reason:
                reason = " ".join(e["summary"] for e in selected)
            return reason[:400].rstrip(".") + ". Human review required."
        if outcome not in ("link", "alias", "match") or not po:
            raise ValueError("No evidence for that outcome")
        order = self.store.order(po)
        if not order or order.po != po or vendor(order.supplier) != vendor(self.doc.supplier):
            raise ValueError("Invalid candidate")
        for tool in ("compare_order", "check_ledger"):
            if not any(e["name"] == tool and e["args"]["po"] == po for e in selected):
                raise ValueError(f"Cite the {tool} result on the selected order")
        for e in self.entries:
            if e["name"] == "inspect_source" and (not e["facts"]["readable"] or e["facts"]["warnings"]
                                                  or e["facts"]["differences"]):
                raise ValueError("Contradictory source")
        codes = {f["code"] for f in self.initial}
        if outcome == "link":
            if (codes != {"order"} or self.doc.po or "search_orders" not in by_tool
                    or self.candidates() != [order] or len(self.orders) > 8):
                raise ValueError("No unique match")
            return f"Only {po} matches the supplier, every line and all totals. Confirm the missing reference."
        issues = check(self.doc, order)
        if outcome == "alias":
            if not issues or codes != {"description"} or any(f["code"] != "description" for f in issues):
                raise ValueError("Unresolved exception")
            for issue in issues:
                line = self.doc.lines[issue["row"]]
                target = next(l for l in order.lines if identifier(l.sku) == identifier(line.sku))
                if not alias_for(self.doc, line, target) or not any(
                        e["name"] == "lookup_item" and e["args"]["sku"] == line.sku for e in selected):
                    raise ValueError("Unverified alias")
            return f"The supplier catalogue confirms the alternate wording on {po}. Confirm the item before posting."
        if issues or codes != {"pending"}:
            raise ValueError("Match is only valid on a clean invoice with a printed reference")
        return f"All {len(order.lines)} lines, tax and total match {po}. No related receipt found."
