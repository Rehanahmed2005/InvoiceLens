import tempfile
import unittest
from pathlib import Path

from evaluation.study import summarize


class Study(unittest.TestCase):
    def test_no_claim_without_observations(self):
        self.assertIsNone(summarize(Path("evaluation/study.csv")))

    def test_only_complete_pairs(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "fixture.csv")
            heading = Path("evaluation/study.csv").read_text()
            row = "test-1,fixture,A,manual,120,90,4,5,Test row\n"
            file.write_text(heading + row)
            self.assertEqual(summarize(file)["median_assisted_minutes"], 1.5)
            for invalid in [row + row, row.replace("90", ""), row.replace("120", "0")]:
                file.write_text(heading + invalid)
                with self.assertRaises(ValueError):
                    summarize(file)
