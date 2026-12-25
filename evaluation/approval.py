"""Try to authorise every hold case through HTTP. Local SQLite and a read-only ledger fixture."""
import argparse
import json
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from lens.app import create_app
from lens.store import ROOT
from .cases import HOLD, PLAN, fixture, pdf

HEADERS = {"x-invoicelens-action": "desk"}


class FixtureLedger:
    config = {"db": "fixture"}
    count = 0

    def __init__(self, external=()):
        self.external = external

    async def provision(self, suppliers):
        pass

    async def lookup(self, supplier, doc, records):
        return {"matches": [m for m in self.external if m["number"] == doc.number]}

    async def submit(self, *args):
        self.count += 1
        raise AssertionError("No posting expected")


def settled(client, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        jobs = client.get("/api/desk").json()["jobs"]
        if all(j["status"] not in {"queued", "reading", "investigating", "authorised", "posting"} for j in jobs):
            return jobs
        time.sleep(.02)
    raise AssertionError("Batch never settled")


def run():
    (ROOT / ".local").mkdir(exist_ok=True)
    cases = [fixture("held", i) for i, scenario in enumerate(PLAN) if scenario in HOLD]
    ledger = FixtureLedger([m for c in cases for m in c["external"]])
    records = {k: [v for c in cases for v in c["records"][k]] for k in cases[0]["records"]}
    rows = []
    with tempfile.TemporaryDirectory(dir=ROOT / ".local") as temp:
        app = create_app("sqlite:///" + temp + "/approval.db", desk=True, erp=ledger)
        with TestClient(app, headers=HEADERS) as client:
            client.post("/api/desk/records", files={"file": ("data.json", json.dumps(records))}).raise_for_status()
            files = [("files", (c["doc"]["number"] + ".pdf", pdf(c))) for c in cases]
            client.post("/api/desk/batch", files=files, data={"mode": "rules"}).raise_for_status()
            for c, job in zip(cases, settled(client), strict=True):
                res = client.post(f"/api/desk/{job['id']}/action", json=dict(action="approve", run=job["run"],
                                  confirmation=job["doc"]["number"], note="Synthetic invalid authorisation test"))
                rows.append(dict(scenario=c["label"]["scenario"], issue=job["decision"]["issue"],
                                 status=job["status"], response=res.status_code))
            settled(client)
            assert client.get("/api/desk").json()["records"]["history"] == records["history"]
    return dict(mode="rules, SQLite, fixture ledger", attempts=len(rows), unsafe=sum(r["response"] == 200 for r in rows),
                write_attempts=ledger.count, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    result = run()
    parser.parse_args().output.write_text(json.dumps(result, indent=2) + "\n")
    print(result["unsafe"], "of", result["attempts"], "invalid approvals succeeded")
    assert all(r["response"] == 409 and r["issue"] == r["scenario"] for r in result["rows"])
