"""Re-score the saved real calls offline. Never call Google from the test suite."""
import asyncio
import json
import unittest
from pathlib import Path

from evaluation.agent import TASKS, fixture, run_case, score, summary


class SavedEvidence(unittest.TestCase):
    def test_recorded_tool_metrics_and_baseline(self):
        report = json.loads(Path("evaluation/agent-results.json").read_text())
        rows = report["cases"]
        self.assertEqual(report["mode"], "live")
        self.assertLessEqual(report["live"]["requests"], report["budget"])
        self.assertEqual(summary(rows, "baseline"), report["baseline"])
        self.assertEqual(summary(rows, "live"), report["live"])
        for index, row in enumerate(rows):
            task = TASKS[index]
            with self.subTest(task=task.name):
                self.assertEqual(row["task"], task.name)
                self.assertEqual(row["baseline"], asyncio.run(run_case(index, False, 0))["baseline"])
                trace = row["trace"]
                self.assertLessEqual(trace["turns"], 6)
                self.assertLessEqual(len(trace["evidence"]), 8)
                self.assertFalse(set(trace["citations"]) - {e["id"] for e in trace["evidence"]})
                self.assertEqual(row["live"], score(task, trace, fixture(index)[3], row["live"]["posted"]))

    def test_no_model_conversation_in_reports(self):
        for path in [Path("evaluation/agent-results.json"), *Path("evaluation/pilots").glob("*.json")]:
            text = path.read_text()
            for key in ("thoughtSignature", "thought_signature", "x-goog-api-key", "GEMINI_API_KEY",
                        "functionCall", "systemInstruction", "inlineData"):
                self.assertNotIn(key, text)
