import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from evaluation.run import evaluate, summarize
from lens.extract import DocumentError, local


class Evaluation(unittest.TestCase):
    def test_unreadable_file_counts_every_field_as_a_miss(self):
        def fail(*_):
            raise DocumentError("Unreadable scan")
        result = summarize([evaluate(1, fail)])
        self.assertGreater(result["fields"], 0)
        self.assertEqual(result["correct"], 0)
        self.assertEqual(result["caught"], 0)
        self.assertEqual(result["unreadable"], 1)

    def test_correct_code_wrong_item_is_a_miss(self):
        def wrong_item(data, mime):
            invoice = local(data, mime)
            # Case 2 has the changed price on the last printed row.
            invoice.lines[-1].price = "5438.75"
            invoice.lines[0].price = "21.00"
            return invoice

        result = evaluate(1, wrong_item)
        self.assertIn("price", result["found"])
        self.assertEqual(result["caught"], 0)

    def test_oracle_and_observations_are_exported(self):
        with TemporaryDirectory() as folder:
            result = evaluate(11, local, Path(folder))
            self.assertEqual(result["caught"], 2)
            self.assertTrue((Path(folder) / result["file"]).exists())
            self.assertIn('"observed"', (Path(folder) / "case-12.json").read_text())
