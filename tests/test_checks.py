import unittest

from lens.checks import Invoice, Order, check, normalize, numeric, order_totals, vendor


def example():
    doc = Invoice(supplier="Atlas   Pvt. LTD", number=" IN  / 10 ", po="PO-41",
                  date="16 Dec 2026", currency="₹", subtotal="1,000", tax="180", total="1,180.00",
                  lines=[dict(sku="A-1", description="Spools", qty="2.00", price="Rs. 500", amount="1000")])
    order = Order(supplier="Atlas Private Limited", po="PO41", date="2026-12-15",
                  currency="INR", tax_rate="18", lines=normalize(doc).lines)
    return doc, order


class Checks(unittest.TestCase):
    def test_formats(self):
        doc, order = example()
        self.assertEqual(numeric("₹ 1,20,030.6"), "120030.60")
        self.assertEqual(vendor(doc.supplier), vendor(order.supplier))
        self.assertEqual(normalize(doc).date, "2026-12-16")
        self.assertEqual(check(normalize(doc), order), [])
        self.assertEqual(order_totals(order)["total"], "1180.00")

    def test_malformed_money(self):
        for bad in ["NaN", "1e3", "-12", "1,34", "1.005", "Infinity", ""]:
            self.assertEqual(numeric(bad), "")

    def test_oversized_quantity_is_held(self):
        doc, order = example()
        doc.lines[0].qty = "99999999999999"
        doc.lines[0].price = "99999999999999"
        self.assertIn("incomplete", {x["code"] for x in check(normalize(doc), order)})

    def test_recompute_even_with_no_order(self):
        doc, _ = example()
        doc.lines[0].amount, doc.total = "980", "999"
        self.assertEqual({x["code"] for x in check(normalize(doc), None)},
                         {"order", "extension", "subtotal", "total"})

    def test_duplicate_rows_do_not_cancel(self):
        doc, order = example()
        doc.lines *= 2
        flags = check(normalize(doc), order)
        self.assertTrue(any(x["code"] == "repeated" and x["blocked"] for x in flags))

    def test_low_confidence_or_invalid_data_prevents_posting(self):
        for key, bad in dict(number="", total="0", date="08/12/2025", currency="EUR",
                             supplier="Someone else", uncertain=["Unreadable footer"]).items():
            doc, order = example()
            setattr(doc, key, bad)
            self.assertTrue(any(x["blocked"] for x in check(normalize(doc), order)), key)
