"""Trusted side of the batch desk. No LLM, network, float arithmetic or write access."""
import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .checks import D, Invoice, identifier, money, normalize, space, vendor

Code = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]{1,47}$")]
Label = Annotated[str, Field(min_length=1, max_length=100)]
Qty = Annotated[str, Field(pattern=r"^\d{1,7}(\.\d{1,2})?$")]
Day = Annotated[str, Field(pattern=r"^\d{4}-\d\d-\d\d$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: Code


class Supplier(Record):
    name: Label
    aliases: list[Label] = Field(default_factory=list, max_length=12)


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sku: Code
    name: Label
    aliases: list[Label] = Field(default_factory=list, max_length=12)
    qty: Qty
    price: Qty


class Purchase(Record):
    vendor: Code
    kind: Literal["goods", "service"] = "goods"
    date: Day
    currency: Literal["INR", "USD", "GBP", "EUR"]
    tax: Literal["0", "5", "12", "18"]
    lines: list[Item] = Field(min_length=1, max_length=100)


class Allocation(Record):
    order: Code
    date: Day
    units: dict[Code, Qty] = Field(min_length=1, max_length=100)


class Books(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vendors: list[Supplier] = []
    orders: list[Purchase] = []
    receipts: list[Allocation] = []
    history: list[Allocation] = []

    @model_validator(mode="after")
    def consistent(self):
        for group in (self.vendors, self.orders, self.receipts):
            if len(group) > 2000 or len({identifier(r.id) for r in group}) != len(group):
                raise ValueError("Duplicate IDs or too many records")
        names = [vendor(n) for v in self.vendors for n in [v.name, *v.aliases]]
        if not all(names) or len(set(names)) != len(names):
            raise ValueError("Supplier names and aliases must identify a single vendor")
        orders = {o.id: o for o in self.orders}
        vendors = {v.id for v in self.vendors}
        for o in self.orders:
            date.fromisoformat(o.date)
            if (o.vendor not in vendors or len({i.sku for i in o.lines}) != len(o.lines)
                    or any(min(D(i.qty), D(i.price)) <= 0 for i in o.lines)):
                raise ValueError("Check order vendor, items and amounts")
        for row in self.receipts + self.history:
            o = orders.get(row.order)
            date.fromisoformat(row.date)
            if (not o or date.fromisoformat(row.date) > date.today() or row.date < o.date or not row.units.keys() <= {i.sku for i in o.lines}
                    or any(D(q) <= 0 for q in row.units.values())):
                raise ValueError("Invalid allocation, date or order")
        if len({(orders[r.order].vendor, identifier(r.id)) for r in self.history}) != len(self.history):
            raise ValueError("Repeated historical bill")
        return self

    def merge(self, data):
        current = self.model_dump()
        if not isinstance(data, dict) or not data or data.keys() - current.keys():
            raise ValueError("Expected vendors, orders, receipts or history")
        for key, values in data.items():
            if not isinstance(values, list):
                raise ValueError("Expected record arrays")
            current[key].extend(values)
        return Books.model_validate(current)

    def supplier(self, doc):
        return next((v for v in self.vendors if vendor(doc.supplier) in
                     {vendor(n) for n in [v.name, *v.aliases]}), None)

    def purchases(self, supplier):
        return [o for o in self.orders if supplier and o.vendor == supplier.id]

    def scope(self, doc):
        """All records that can change this invoice, including a printed PO owned elsewhere."""
        supplier = self.supplier(doc)
        orders = self.purchases(supplier)
        codes = {o.id for o in orders}
        printed = next((o for o in self.orders if identifier(o.id) == identifier(doc.po)), None)
        return (supplier, orders, printed,
                [r for r in self.receipts if r.order in codes],
                [h for h in self.history if h.order in codes])


def clean(raw: Invoice):
    raw = raw.model_copy(deep=True)
    currency = raw.currency.strip().upper()
    for row, fields in [(raw, ("subtotal", "tax", "total")), *((i, ("price", "amount")) for i in raw.lines)]:
        for field in fields:
            value = space(getattr(row, field))
            if currency in ("USD", "EUR", "GBP"):
                if value.upper().startswith(currency + " "):
                    value = value[4:].strip()
                if not re.fullmatch(r"[0-9,.]+", value):
                    value = ""
            setattr(row, field, value)
    return normalize(raw)


def arithmetic(doc):
    if (doc.uncertain or not doc.lines or not doc.date or doc.date > date.today().isoformat()
            or not re.fullmatch("[A-Z0-9]{2,48}", identifier(doc.number))
            or doc.currency not in ("INR", "GBP", "USD", "EUR")
            or not all((doc.subtotal, doc.tax, doc.total))
            or any(not all((i.sku, i.description, i.qty, i.amount, i.price)) for i in doc.lines)):
        return "incomplete"
    if len({i.sku for i in doc.lines}) != len(doc.lines):
        return "repeated line"
    if any(money(D(i.qty) * D(i.price)) != i.amount for i in doc.lines):
        return "line math"
    if (money(sum(D(i.amount) for i in doc.lines)) != doc.subtotal
            or money(D(doc.tax) + D(doc.subtotal)) != doc.total or D(doc.total) <= 0):
        return "total math"
    return ""


def balance(order, books):
    def total(group, sku):
        return sum((D(r.units.get(sku, "0")) for r in group if r.order == order.id), D(0))
    return {i.sku: {"ordered": i.qty, "accepted": str(total(books.receipts, i.sku)),
                    "billed": str(total(books.history, i.sku))} for i in order.lines}


def compare(doc, order, books):
    """A receipt can arrive after the invoice. Only recorded acceptances count."""
    if doc.currency != order.currency:
        return "currency"
    if doc.date < order.date:
        return "date"
    items = {i.sku: i for i in order.lines}
    amounts = balance(order, books)
    for line in doc.lines:
        item = items.get(line.sku)
        if not item or space(line.description).casefold() not in {
                space(n).casefold() for n in [item.name, *item.aliases]}:
            return "product"
        if D(line.price) != D(item.price):
            return "price"
        row = amounts[line.sku]
        accepted, billed = D(row["accepted"]), D(row["billed"])
        if accepted > D(item.qty) or billed > accepted:
            return "conflicting records"
        if billed + D(line.qty) > D(item.qty):
            return "previous billing" if billed else "quantity"
        if accepted < billed + D(line.qty):
            return "missing receipt" if not accepted else "short delivery"
    if money(D(doc.subtotal) * D(order.tax) / 100) != doc.tax:
        return "tax"
    return ""


def reconcile(doc, books, *, direct=False, ledger=None):
    """Recompute independently of the model's selection, even when a tool was skipped."""
    supplier = books.supplier(doc)
    orders = books.purchases(supplier)
    printed = next((o for o in books.orders if identifier(o.id) == identifier(doc.po)), None)
    flags = []
    def result(issue="", order=None):
        return dict(issue=issue, repairs=flags, order=order.id if order else "",
                    vendor=supplier.id if supplier else "", ready=not issue,
                    balance=balance(order, books) if order else {})

    if problem := arithmetic(doc):
        return result(problem)
    if not supplier:
        return result("supplier")
    if vendor(doc.supplier) != vendor(supplier.name):
        flags.append("supplier alias")
    if printed and printed not in orders:
        return result("supplier conflict")
    if any(identifier(r.id) == identifier(doc.number) and r.order in {o.id for o in orders}
           for r in books.history) or (ledger and ledger["matches"]):
        return result("duplicate")
    if ledger and ledger.get("problem"):
        return result("ledger conflict")
    if not printed:
        flags.append("unknown reference" if doc.po else "missing reference")
        if direct:
            return result(flags[-1])
        candidates = [o for o in orders if not compare(doc, o, books)]
        if len(candidates) > 1:
            return result("ambiguous")
        if not candidates:
            if len(orders) == 1:
                return result(compare(doc, orders[0], books), orders[0])
            return result("no supporting order")
        printed = candidates[0]
    if issue := compare(doc, printed, books):
        return result(issue, printed)
    if any(space(i.name).casefold() != line.description.casefold()
           for i in printed.lines for line in doc.lines if line.sku == i.sku):
        flags.append("item alias")
    if direct and flags:
        return result(flags[0], printed)
    return result(order=printed)


def allocation(doc, order):
    return Allocation(id=identifier(doc.number), order=order, date=doc.date,
                      units={i.sku: i.qty for i in doc.lines})
