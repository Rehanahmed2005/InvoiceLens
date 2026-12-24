import json
import tempfile
import unittest
from pathlib import Path

from evaluation.fixtures import case
from lens.orders import read_orders


class PurchaseOrders(unittest.TestCase):
    def test_custom_order(self):
        with tempfile.TemporaryDirectory() as path:
            file = Path(path, "orders.json")
            order, _ = case(99)
            file.write_text(json.dumps([order]))
            self.assertEqual(read_orders(file)[0].model_dump(), order)
            with self.assertRaisesRegex(ValueError, "repeated"):
                read_orders(file, file)
            order["lines"][1]["amount"] = "42.00"
            file.write_text(json.dumps([order]))
            with self.assertRaisesRegex(ValueError, "calculation"):
                read_orders(file)
