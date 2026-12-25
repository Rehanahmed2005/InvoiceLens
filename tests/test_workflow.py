import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from evaluation.fixtures import case, render
from lens.app import create_app


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.url = "sqlite:///" + str(Path(temp.name) / "workflow.db")
        self.app = create_app(self.url, seed=False)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def workspace(self):
        return self.client.get("/api/workspace").json()

    def upload(self, data):
        res = self.client.post("/api/invoices", files={"file": ("invoice.pdf", data)})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def test_replay_duplicate_and_parallel_send(self):
        doc = case(0)[1]
        same = render(doc)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(self.upload, [same] * 4))
        self.assertEqual(sum(not r["duplicate"] for r in results), 1)
        self.assertTrue(self.upload(render(doc, 1, "jpg"))["duplicate"])
        doc["number"] = "inv / 1048"
        self.assertTrue(self.upload(render(doc))["duplicate"])
        route = "/api/invoices/" + results[0]["id"] + "/send"
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(lambda _: self.client.post(route).json(), range(6)))
        self.assertEqual(len(set(r["receipt"] for r in replies)), 1)
        self.assertFalse(any(r["created_new"] for r in replies))
        self.assertEqual(len(self.workspace()["bills"]), 1)

    def test_lost_response_and_restart(self):
        agent = self.app.state.agent
        with patch.object(agent.store, "mark_posted", return_value=None):
            key = self.upload(render(case(1)[1]))["id"]
        original = self.workspace()
        self.assertEqual(original["invoices"][0]["status"], "approved")
        with TestClient(create_app(self.url, seed=False)) as client:
            reply = client.post(f"/api/invoices/{key}/send").json()
            self.assertFalse(reply["created_new"])
            state = client.get("/api/workspace").json()
            self.assertEqual(state["invoices"][0]["status"], "posted")
            self.assertEqual(state["bills"], original["bills"])

    def test_cannot_bypass_a_hold(self):
        id_ = self.upload(render(case(0, ["tax"])[1]))["id"]
        route = f"/api/invoices/{id_}"
        self.assertEqual(self.client.post(route + "/send").status_code, 409)
        self.assertEqual(self.client.get(route + "/preview").headers["content-type"], "image/jpeg")
        review = route + "/decision"
        approve = {"action": "approve", "note": "Incorrect tax"}
        self.assertEqual(self.client.post(review, json=approve).status_code, 409)
        self.assertEqual(self.client.post(review, json=dict(action="reject", note="   ")).status_code, 422)
        self.assertEqual(self.client.post(review, json=dict(action="reject", note="Fix GST")).status_code, 200)
        self.assertEqual(self.workspace()["bills"], [])
        # A corrected document with the same invoice number can replace a rejection.
        self.assertFalse(self.upload(render(case(0)[1]))["duplicate"])
        self.assertEqual(len(self.workspace()["bills"]), 1)

    def test_competing_decisions(self):
        key = self.upload(render(case(0, ["price"])[1]))["id"]
        def decide(action):
            return self.client.post(f"/api/invoices/{key}/decision",
                                    json={"note": "Automated test", "action": action}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(decide, ["approve", "reject"])), [200, 409])
        state = self.workspace()
        self.assertEqual(len(state["bills"]), int(state["invoices"][0]["status"] == "posted"))

    def test_api_issues(self):
        self.assertEqual(self.client.post("/api/samples/1", headers={"Origin": "https://untrusted.example"}).status_code, 403)
        self.assertEqual(self.client.post("/api/invoices", files={"file": ("a.png", b"x")}).status_code, 422)
        self.assertEqual(self.workspace()["bills"], [])

    def test_order_claim_prevents_renumbered_bill_and_competing_approvals(self):
        doc = case(2)[1]
        self.upload(render(doc))
        doc["number"] = "NEW-1234"
        self.upload(render(doc))
        state = self.workspace()
        self.assertEqual(len(state["bills"]), 1)
        self.assertEqual(state["invoices"][0]["findings"][0]["code"], "duplicate")
        change = case(1, ["price"])[1]
        ids = [self.upload(render(dict(change, number=f"R-{i}")))["id"] for i in range(2)]
        def approve(key):
            return self.client.post(f"/api/invoices/{key}/decision",
                                    json=dict(action="approve", note="Verified")).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(approve, ids)), [200, 409])
        self.assertEqual(len(self.workspace()["bills"]), 2)

    def test_seed_once(self):
        for _ in range(2):
            with TestClient(create_app(self.url)) as app:
                result = app.get("/api/workspace").json()
                self.assertEqual(len(result["invoices"]), 10)
                self.assertEqual(len(result["bills"]), 6)

    def test_ui_examples_and_report(self):
        samples = self.workspace()["samples"]
        for path in samples:
            url = "/api/samples/" + path
            self.assertFalse(self.client.post(url).json()["duplicate"])
            self.assertTrue(self.client.post(url).json()["duplicate"])
        state = self.workspace()
        self.assertEqual({i["status"] for i in state["invoices"]}, {"posted", "review"})
        self.assertEqual(len(state["bills"]), 1)
        self.assertEqual(self.client.get("/api/report").json()["summary"], state["results"])
        self.assertEqual(self.client.post("/api/samples/orders.json").status_code, 404)
