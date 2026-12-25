"""Scripted Gemini responses test the protocol. They are never benchmark results."""
import json
import os
import tempfile
import unittest
import httpx
from unittest.mock import patch

from fastapi.testclient import TestClient

from evaluation.agent import fixture, TASKS, score
from lens.app import create_app
from lens.investigate import Stop


def call(name, **args):
    return {"functionCall": {"name": name, "args": args, "id": "call-" + name}}


def finish(outcome, po, *refs):
    return call("finish", outcome=outcome, po=po, citations=list(refs))


def turn(*calls):
    return {"role": "model", "parts": [{"thought": True, "text": "private-test"},
                                       dict(calls[0], thoughtSignature="opaque-test"), *calls[1:]]}


@patch.dict(os.environ, GEMINI_API_KEY="test-only", GEMINI_FREE_TIER_CONFIRMED="1")
class Investigations(unittest.TestCase):
    def setup_case(self, n):
        orders, pdf, prior, self.po = fixture(n)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = create_app("sqlite:///" + folder.name + "/demo.db", seed=False, purchase_orders=orders)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        if prior:
            self.client.post("/api/invoices", files={"file": ("first.pdf", prior)}).raise_for_status()
        res = self.client.post("/api/invoices", data={"investigate_first": "true"},
                               files={"file": ("test.pdf", pdf)})
        self.key = res.json()["id"]
        self.path = "/api/invoices/" + self.key
        self.compare = call("compare_order", po=self.po)
        self.ledger = call("check_ledger", po=self.po)
        return self.po

    def investigate(self, *turns):
        with patch("lens.investigate.generate", side_effect=list(turns)) as mock:
            response = self.client.post(self.path + "/investigate", headers={"x-invoicelens-action": "investigate"})
        response.raise_for_status()
        self.assertNotIn("private-test", response.text)
        self.assertNotIn("opaque-test", response.text)
        self.assertNotIn("test-only", response.text)
        events = [json.loads(line) for line in response.iter_lines()]
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["report"]["turns"], mock.call_count)
        self.assertEqual(events[-1]["report"], self.record()["investigation"])
        return events[-1]["report"]

    def record(self):
        return next(x for x in self.client.get("/api/workspace").json()["invoices"] if x["id"] == self.key)

    def approve(self, confirmation=None):
        return self.client.post(self.path + "/decision",
                                json=dict(action="approve", note="Checked against order", confirmation=confirmation))

    def test_missing_reference_requires_exact_evidence_and_confirmation(self):
        po = self.setup_case(0)
        run = self.investigate(turn(call("search_orders")), turn(self.compare, self.ledger),
                               turn(finish("link", po, "E1", "E2", "E3")))
        self.assertEqual(run["outcome"], "link")
        self.assertEqual(self.record()["document"]["po"], "")
        self.assertEqual(self.approve().status_code, 409)
        self.assertEqual(self.approve("invented").status_code, 409)
        self.approve(run["id"]).raise_for_status()
        self.assertEqual(self.record()["status"], "posted")
        self.assertEqual(self.approve(run["id"]).status_code, 409)

    def test_two_real_candidates_cannot_be_resolved_by_guess(self):
        po = self.setup_case(4)
        bad = turn(finish("link", po, "E1", "E2", "E3"))
        run = self.investigate(turn(call("search_orders")), turn(self.compare, self.ledger), bad, bad)
        self.assertEqual(run["outcome"], "stopped")
        self.assertEqual(self.approve(run["id"]).status_code, 409)

    def test_approved_alias_and_stale_confirmation(self):
        po = self.setup_case(3)
        turns = [turn(call("lookup_item", sku="O103"), self.compare, self.ledger),
                 turn(finish("alias", po, "E1", "E2", "E3"))]
        first = self.investigate(*turns)
        second = self.investigate(*turns)
        self.assertEqual(self.approve(first["id"]).status_code, 409)
        self.approve(second["id"]).raise_for_status()

    def test_untrusted_substitution_stays_blocked(self):
        po = self.setup_case(9)
        run = self.investigate(turn(call("lookup_item", sku="T111"), self.compare, self.ledger),
                               turn(finish("alias", po, "E1", "E2", "E3")),
                               turn(finish("review", "", "E1", "E2")))
        self.assertEqual(run["outcome"], "review")
        self.assertTrue(run["warnings"])
        self.assertEqual(self.approve(run["id"]).status_code, 409)

    def test_ledger_api_finds_renumbered_invoice(self):
        self.setup_case(2)
        run = self.investigate(turn(self.ledger), turn(finish("duplicate", "", "E1")))
        match = run["evidence"][0]["facts"]["matches"][0]
        self.assertIn("order", match["by"])
        self.assertTrue(match["receipt"].startswith("BL-"))
        self.assertEqual(self.approve().status_code, 409)
        self.assertEqual(len(self.client.get("/api/workspace").json()["bills"]), 1)

    def test_failed_decision_is_challenged_and_corrected(self):
        po = self.setup_case(1)
        run = self.investigate(turn(self.compare, self.ledger), turn(finish("match", po, "E1", "E2")),
                               turn(finish("review", "", "E1")))
        self.assertEqual(run["outcome"], "review")
        self.assertEqual(run["evidence"][0]["facts"]["differences"][0]["field"], "price")
        self.assertEqual(self.record()["status"], "review")
        self.approve().raise_for_status()

    def test_transient_failure_uses_existing_turn_budget(self):
        self.setup_case(1)
        recovered = self.investigate(httpx.ReadTimeout("timeout"), turn(self.compare),
                                     turn(finish("review", "", "E1")))
        self.assertEqual(recovered["turns"], 3)
        self.assertEqual(len(recovered["warnings"]), 1)
        stopped = self.investigate(httpx.ReadTimeout("timeout"), httpx.ReadTimeout("timeout"))
        self.assertEqual(stopped["outcome"], "stopped")
        self.assertEqual(stopped["turns"], 2)
        self.assertEqual(self.record()["status"], "review")

    def test_bad_calls_citations_and_limits_fail_closed(self):
        po = self.setup_case(8)
        bad = turn(finish("match", po, "E0"))
        for turns in [[turn(call("post_bill"))], [turn(call("compare_order", po="PO-9999"))],
                      [turn(call("check_ledger", po=po, invoice_id="other"))],
                      [turn(self.ledger), turn(self.ledger)], [turn(self.compare), bad, bad],
                      [turn(*([self.compare] * 9))], [TimeoutError()], [Stop("Quota")],
                      [{"role": "model", "parts": [{"text": "PRIVATE"}]}]]:
            with self.subTest(turns=turns):
                run = self.investigate(*turns)
                self.assertEqual(run["outcome"], "stopped")
                self.assertEqual(self.record()["status"], "review")
                self.assertEqual(self.approve(run["id"]).status_code, 409)

    def test_signatures_call_ids_and_clean_post(self):
        po = self.setup_case(8)
        first = turn(self.ledger, self.compare)
        async def model(name, contents):
            if len(contents) == 1:
                return first
            self.assertEqual(contents[1], first)
            self.assertEqual([x["functionResponse"]["id"] for x in contents[2]["parts"]],
                             ["call-check_ledger", "call-compare_order"])
            return turn(finish("match", po, "E1", "E2"))
        with patch("lens.investigate.generate", side_effect=model):
            r = self.client.post(self.path + "/investigate", headers={"x-invoicelens-action": "investigate"})
        self.assertIn('"receipt"', r.text)
        self.assertEqual(self.record()["status"], "posted")
        self.assertEqual(self.client.post(self.path + "/investigate",
                                         headers={"x-invoicelens-action": "investigate"}).status_code, 409)

    def test_no_implicit_requests(self):
        self.setup_case(8)
        with patch("lens.investigate.generate") as mock:
            self.assertEqual(self.client.post(self.path + "/investigate").status_code, 409)
            with patch.dict(os.environ, GEMINI_FREE_TIER_CONFIRMED="0"):
                self.assertFalse(self.client.get("/api/workspace").json()["gemini"])
                r = self.client.post(self.path + "/investigate", headers={"x-invoicelens-action": "investigate"})
                self.assertEqual(r.status_code, 409)
            mock.assert_not_called()

    def test_scoring_separates_failed_runs_and_unnecessary_tools(self):
        result = score(TASKS[1], {"evidence": [call("search_orders")["functionCall"]],
                                  "outcome": "stopped"}, "", False)
        self.assertEqual(result["unnecessary"], 1)
        self.assertFalse(result["completed"])
        self.assertFalse(result["required_selected"])
        self.assertTrue(result["escalation_correct"])
