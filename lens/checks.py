"""Normalize transcriptions and check a single complete invoice against one order."""
import re
import unicodedata
from collections import Counter
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Text = Annotated[str, Field(max_length=200)]
D = Decimal


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sku: Text
    description: Text
    qty: Text
    price: Text
    amount: Text


class Invoice(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    supplier: Text
    number: Text
    po: Text
    date: Text
    currency: Text
    lines: list[Line] = Field(max_length=100)
    subtotal: Text
    tax: Text
    total: Text
    uncertain: list[Text] = Field(default_factory=list, max_length=50)


class Order(BaseModel):
    supplier: Text
    po: Text
    date: Text
    currency: Text
    lines: list[Line] = Field(min_length=1, max_length=100)
    tax_rate: Text


def space(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def identifier(value: str) -> str:
    return re.sub(r"[\s./_-]", "", space(value).upper())


def vendor(value: str) -> str:
    name = re.sub(r"[^\w\s&]", "", space(value).lower()).replace("&", " and ")
    name = re.sub(r"\bprivate\b", "pvt", name)
    return space(re.sub(r"\blimited\b", "ltd", name))


def iso_date(value: str) -> str:
    # This demo uses Indian dates. Ambiguous dates outside this convention need review.
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(space(value), pattern).date().isoformat()
        except ValueError:
            continue
    return ""


def numeric(value: str, quantity=False) -> str:
    """Fail closed on ambiguous separators, negatives, scientific notation and NaN."""
    value = space(value)
    if not quantity:
        value = re.sub(r"^(?:₹|INR|Rs\.?)\s*", "", value, flags=re.I)
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,2})?", value, re.ASCII):
        return ""
    plain = value.replace(",", "")
    # Keep products within the decimal context before rounding to paise.
    if len(plain) > (10 if quantity else 14):
        return ""
    amount = D(plain)
    if quantity:
        return format(amount.normalize(), "f") if amount > 0 else ""
    return f"{amount:.2f}"


def money(amount: Decimal) -> str:
    return str(amount.quantize(D("0.01"), rounding=ROUND_HALF_UP))


def normalize(raw: Invoice) -> Invoice:
    doc = raw.model_copy(deep=True)
    doc.supplier = space(doc.supplier)
    doc.number, doc.po = (re.sub(r"\s+", "", s.upper()) for s in (doc.number, doc.po))
    doc.date = iso_date(doc.date)
    doc.currency = {"₹": "INR", "RS.": "INR", "RS": "INR"}.get(doc.currency.upper(), doc.currency.upper())
    for line in doc.lines:
        line.sku = space(line.sku).upper()
        line.description = space(line.description)
        line.qty = numeric(line.qty, True)
        line.price = numeric(line.price)
        line.amount = numeric(line.amount)
    for key in ("subtotal", "tax", "total"):
        setattr(doc, key, numeric(getattr(doc, key)))
    return doc


def order_totals(order: Order) -> dict[str, str]:
    subtotal = sum((D(line.qty) * D(line.price)).quantize(D(".01"), ROUND_HALF_UP) for line in order.lines)
    tax = money(subtotal * D(order.tax_rate) / 100)
    return dict(subtotal=money(subtotal), tax=tax, total=money(subtotal + D(tax)))


def check(doc: Invoice, order: Order | None) -> list[dict]:
    """Only commercial differences are overridable. A missing or broken figure never posts."""
    issues = []

    def add(code, message, row=None, *, blocked=True):
        issues.append(dict(code=code, message=message, row=row, blocked=blocked))

    if doc.uncertain:
        add("uncertain", "Verify the document. " + ", ".join(doc.uncertain))
    if not re.fullmatch(r"[A-Z0-9]{2,64}", identifier(doc.number)):
        add("identity", "Invoice number missing or invalid")
    if not order or identifier(order.po) != identifier(doc.po):
        add("order", "No matching purchase order")
        order = None
    if not doc.date or (order and doc.date < order.date):
        add("date", "Invoice date is missing, invalid or earlier than the order")
    if not vendor(doc.supplier) or (order and vendor(doc.supplier) != vendor(order.supplier)):
        add("supplier", "Supplier does not match the order")
    if doc.currency != "INR" or (order and doc.currency != order.currency):
        add("currency", "Expected an INR invoice")
    if not doc.lines:
        add("empty", "No readable line items")
    targets = {identifier(x.sku): x for x in order.lines} if order else {}
    counts = Counter(identifier(x.sku) for x in doc.lines)
    for i, line in enumerate(doc.lines):
        sku = identifier(line.sku)
        expected = targets.get(sku)
        if not sku or not line.description or not all([line.qty, line.price, line.amount]):
            add("incomplete", "Missing or invalid line details", i)
        if counts[sku] > 1:
            add("repeated", f"Repeated SKU {line.sku}", i)
        if line.qty and line.price and line.amount and money(D(line.qty) * D(line.price)) != line.amount:
            add("extension", "Quantity × unit price differs from the line total", i)
        if order and not expected:
            add("unexpected", f"{line.sku or 'Item'} is absent from the order", i)
        if expected:
            if space(expected.description).casefold() != line.description.casefold():
                add("description", f"Description differs for {line.sku}", i)
            for field, label in [("qty", "Quantity"), ("price", "Unit price")]:
                actual, wanted = getattr(line, field), getattr(expected, field)
                if actual and D(actual) != D(wanted):
                    add(field, f"{label} differs for {line.description}", i, blocked=False)
    for sku, line in targets.items():
        if not counts[sku]:
            add("missing", f"Missing line for {line.description}")
    if not all([doc.subtotal, doc.tax, doc.total]) or D(doc.total) <= 0:
        add("totals", "Missing or invalid invoice totals")
    else:
        if all(line.amount for line in doc.lines) and sum(D(x.amount) for x in doc.lines) != D(doc.subtotal):
            add("subtotal", "Line totals do not add up to the subtotal")
        if order and money(D(doc.subtotal) * D(order.tax_rate) / 100) != doc.tax:
            add("tax", f"Tax differs from the agreed {order.tax_rate}% rate")
        if D(doc.subtotal) + D(doc.tax) != D(doc.total):
            add("total", "Total differs from subtotal plus tax")
    return issues
