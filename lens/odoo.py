"""Narrow JSON-2 client. Only the isolated company created by ./erp is addressable."""
import asyncio
import json
import re

import httpx

from .checks import D, identifier, money, vendor
from .store import ROOT

CONFIG = ROOT / ".local/erp/config.json"
URL = "http://127.0.0.1:18069/json/2"
FIELDS = ["state", "ref", "name", "lens_key", "lens_order", "invoice_date", "partner_id",
          "currency_id", "amount_untaxed", "amount_tax", "amount_total", "payment_state"]


class ERPError(Exception):
    pass


class Transient(ERPError):
    pass


class Odoo:
    def __init__(self):
        config = json.loads(CONFIG.read_text())
        if not re.fullmatch("lens_test_[a-f0-9]{12}", config["db"]) or CONFIG.stat().st_mode & 0o077:
            raise ERPError("Expected private test credentials from ./erp.")
        self.config = config
        self.requests = 0

    async def call(self, model, method, **values):
        self.requests += 1
        headers = {"Authorization": "Bearer " + self.config["token"],
                   "X-Odoo-Database": self.config["db"]}
        async with httpx.AsyncClient(trust_env=False, timeout=6) as client:
            response = await client.post(f"{URL}/{model}/{method}", headers=headers, json=values)
        if response.status_code >= 500 or response.status_code in (408, 429):
            raise Transient("Odoo unavailable.")
        if response.status_code in (401, 403):
            raise ERPError("Odoo access denied. Check the sandbox credentials.")
        if not response.is_success:
            raise ERPError(f"Odoo declined {model}.{method} ({response.status_code}).")
        try:
            return response.json()
        except ValueError:
            raise Transient("Invalid response from Odoo.") from None

    async def search(self, model, domain, fields):
        return await self.call(model, "search_read", domain=domain, fields=fields, order="id")

    async def check_company(self):
        rows = await self.search("res.company", [], ["name", "currency_id"])
        if (len(rows) != 1 or rows[0]["id"] != self.config["company"]
                or rows[0]["name"] != "InvoiceLens Sandbox" or rows[0]["currency_id"][1] != "INR"):
            raise ERPError("Unexpected accounting company. No changes made.")

    async def partner(self, supplier, create=False):
        rows = await self.search("res.partner", [["lens_vendor", "=", supplier.id]], ["name"])
        if not rows and create:
            await self.call("res.partner", "create", vals_list=[dict(name=supplier.name, is_company=True,
                                                                    lens_vendor=supplier.id, supplier_rank=1)])
            return await self.partner(supplier)
        if len(rows) != 1 or vendor(rows[0]["name"]) != vendor(supplier.name):
            raise ERPError("Vendor missing or inconsistent in Odoo. Check the supplier mapping.")
        return rows[0]["id"]

    async def provision(self, suppliers):
        """Explicit trusted record import only. Never exposed as a model function."""
        await self.check_company()
        for supplier in suppliers:
            await self.partner(supplier, create=True)

    async def moves(self, partner):
        return await self.search("account.move", [["move_type", "=", "in_invoice"],
                                                  ["partner_id", "=", partner]], FIELDS)

    async def lookup(self, supplier, doc, books):
        await self.check_company()
        partner = await self.partner(supplier)
        moves = await self.moves(partner)
        known = {(r.order, identifier(r.id)) for r in books.history}
        matches, history, problem = [], [], ""
        for m in moves:
            ref = identifier(m["ref"] or "")
            info = dict(id=m["id"], number=m["ref"], state=m["state"], order=m["lens_order"],
                        currency=m["currency_id"][1], total=str(m["amount_total"]))
            if ref == identifier(doc.number):
                matches.append(info)
            elif m["state"] != "cancel":
                history.append(info)
                if (m["invoice_date"] == doc.date and info["currency"] == doc.currency
                        and money(D(info["total"])) == doc.total):
                    problem = "Different invoice number with the same date and amount."
                if (m["lens_order"], ref) not in known or m["state"] != "posted":
                    problem = "Reconcile unallocated Odoo bills with supplier history."
        return dict(source="Odoo Community 19", partner=partner, matches=matches[:5],
                    recent=history[-5:], problem=problem)

    async def verify(self, move, doc, order, partner):
        if (move["state"] not in {"draft", "posted"} or move["partner_id"][0] != partner
                or move["ref"] != doc.number or move["invoice_date"] != doc.date
                or move["lens_order"] != order.id or move["currency_id"][1] != doc.currency
                or [money(D(str(move[f]))) for f in ("amount_untaxed", "amount_tax", "amount_total")]
                != [doc.subtotal, doc.tax, doc.total]):
            raise ERPError("Odoo header, tax, currency, state or total differs. Reconcile manually.")
        lines = await self.search("account.move.line", [["move_id", "=", move["id"]]],
                                  ["display_type", "name", "quantity", "price_unit", "account_id",
                                   "debit", "credit", "tax_ids", "price_subtotal"])
        products = [r for r in lines if r["display_type"] == "product"]
        tax_ids = [self.config["taxes"][order.tax]] if order.tax != "0" else []
        if len(products) != len(doc.lines) or any(
                r["name"] != f"{i.sku} {i.description}" or D(str(r["quantity"])) != D(i.qty)
                or D(str(r["price_unit"])) != D(i.price) or r["account_id"][0] != self.config["expense"]
                or r["tax_ids"] != tax_ids or money(D(str(r["price_subtotal"]))) != i.amount
                for r, i in zip(products, doc.lines)):
            raise ERPError("External line differs from the approved bill.")
        debit, credit = (sum(D(str(r[f])) for r in lines) for f in ("debit", "credit"))
        if debit != credit or debit <= 0:
            raise ERPError("Unbalanced journal entry.")
        return dict(id=move["id"], entry=move["name"], state=move["state"], ref=move["ref"],
                    debit_inr=money(debit), credit_inr=money(credit), payment=move["payment_state"])

    async def submit(self, supplier, doc, order, events):
        key = supplier.id + ":" + identifier(doc.number)
        if doc.currency != "INR":
            raise ERPError("Foreign currency reconciled. Configure verified FX rates before posting.")
        for attempt in range(1, 4):
            events.append(f"Attempt {attempt} · look up {key}")
            try:
                await self.check_company()
                partner = await self.partner(supplier)
                async def existing():
                    rows = [m for m in await self.moves(partner) if m["lens_key"] == key
                            or identifier(m["ref"] or "") == identifier(doc.number)]
                    if len(rows) > 1 or (rows and rows[0]["lens_key"] != key):
                        raise ERPError("Conflicting external bill. Check Odoo before retrying.")
                    return rows[0] if rows else None

                move = await existing()
                if not move:
                    tax = [] if order.tax == "0" else [self.config["taxes"][order.tax]]
                    items = [[0, 0, dict(name=f"{i.sku} {i.description}", quantity=float(i.qty),
                                         price_unit=float(i.price), account_id=self.config["expense"],
                                         tax_ids=[[6, 0, tax]])] for i in doc.lines]
                    values = dict(move_type="in_invoice", partner_id=partner, invoice_date=doc.date,
                                  ref=doc.number, lens_key=key, lens_order=order.id,
                                  currency_id=self.config["currencies"][doc.currency], invoice_line_ids=items)
                    events.append("Create vendor bill draft")
                    try:
                        await self.call("account.move", "create", vals_list=[values])
                    except ERPError:
                        if not await existing():
                            raise
                    move = await existing()
                if not move:
                    raise Transient("Draft not yet visible.")
                proof = await self.verify(move, doc, order, partner)
                if move["state"] == "draft":
                    events.append(f"Verified draft #{move['id']} · request posting")
                    try:
                        await self.call("account.move", "action_post", ids=[move["id"]])
                    except ERPError:
                        if (await existing() or {}).get("state") != "posted":
                            raise
                    move = await existing()
                    if not move:
                        raise Transient("Bill not visible after posting.")
                    proof = await self.verify(move, doc, order, partner)
                if proof["state"] != "posted" or proof["entry"] in (False, "/"):
                    raise ERPError("Draft only. Odoo has not confirmed posting.")
                events.append(f"Verified posted journal {proof['entry']}")
                return proof
            except (Transient, httpx.HTTPError):
                events.append("Confirmation unavailable. Reconcile by business identity.")
                if attempt < 3:
                    await asyncio.sleep(0.25 * 2 ** (attempt - 1))
        raise ERPError("Posting unconfirmed after three attempts. Retry to reconcile.")
