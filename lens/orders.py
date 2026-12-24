"""Import immutable purchase orders. Identity and item amounts must be unambiguous."""
import json
from pathlib import Path

from .checks import D, Order, identifier, iso_date, money, numeric, vendor


def read_orders(*files: Path) -> list[Order]:
    orders = {}
    for file in files:
        for raw in json.loads(file.read_text()):
            order = Order.model_validate(raw)
            code = identifier(order.po)
            if not code or code in orders or not vendor(order.supplier):
                raise ValueError(f"Missing supplier or missing/repeated order number in {file.name}")
            if (not iso_date(order.date) or order.date != iso_date(order.date) or order.currency != "INR"
                    or not numeric(order.tax_rate) or D(numeric(order.tax_rate)) > 100):
                raise ValueError(f"Check ISO date, INR currency and tax rate for {order.po}")
            order.tax_rate = format(D(numeric(order.tax_rate)).normalize(), "f")
            skus = set()
            for line in order.lines:
                sku = identifier(line.sku)
                line.price = numeric(line.price)
                line.qty = numeric(line.qty, True)
                if (not sku or sku in skus or not line.description or not line.qty
                        or not line.price or money(D(line.qty) * D(line.price)) != line.amount):
                    raise ValueError(f"Invalid SKU or item calculation for {order.po} / {line.sku}")
                skus.add(sku)
            orders[code] = order
    return list(orders.values())
