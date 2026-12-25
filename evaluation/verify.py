"""Offline verification of archived evidence. Never presented as fresh inference."""
import asyncio
import json
from statistics import median

from lens.buyer import Investigation
from lens.extract import local
from lens.threeway import Books, clean

from .cases import PLAN, ROOT, fixture, pdf
from .desk import FAILURE, aggregate, score


def read(name):
    return json.loads((ROOT / "evaluation" / (name + ".json")).read_text())


class Archived:
    def __init__(self, ledger):
        self.ledger = ledger

    async def lookup(self, *args):
        return self.ledger


async def audit(data):
    split = data["config"]["split"]
    assert data["config"]["mode"] == "live"
    records = data["rows"]
    assert len(records) == len(PLAN)
    for i, row in enumerate(records):
        case = fixture(split, i)
        assert i == row["index"] and case["label"] == row["label"]
        trace = row["live"]["trace"]
        doc = clean(local(pdf(case), "application/pdf"))
        inv = Investigation(doc, Books(**case["records"]), Archived(row["control_ledger"]))
        assert 0 < trace["turns"] <= 6 and len(trace["evidence"]) <= 8
        for entry in trace["evidence"]:
            generated = await inv.run(entry["tool"], entry["args"])
            assert generated | {"turn": entry["turn"]} == entry
        if trace["outcome"] != "stopped":
            inv.verify(trace["outcome"], trace["po"], trace["citations"])
        assert trace["decision"] == inv.decision
        assert score(case["label"], inv.decision or FAILURE) == row["live"]["score"]
    for method, summary in data["summary"].items():
        assert summary == aggregate(records, method)
    return records


def audit_journal():
    entries = {}
    for line in (ROOT / "evaluation/odoo-journal.txt").read_text().splitlines()[2:]:
        if "|" in line:
            key, ref, name, state, payment, debit, credit, copies = [s.strip() for s in line.split("|")]
            assert copies == "1" and debit == credit and ref not in entries
            entries[ref] = dict(id=int(key), ref=ref, entry=name, state=state, payment=payment,
                                debit_inr=debit, credit_inr=credit)
    data = read("journal-results")
    rows = data["rows"]
    assert len(entries) == len(rows) == len({r["key"] for r in rows})
    for row in rows:
        assert row["verified"] and row["excess"] == 0
        assert entries[row["number"]] == row["replay"]
        assert row["replay"]["state"] == "posted" and row["replay"]["payment"] == "not_paid"
        if row["fault"] != "normal":
            assert row["observed"] and row["recovered"]
    assert data["summary"]["recovered"] == sum(r["fault"] != "normal" for r in rows)
    return dict(verified=len(rows), excess=sum(r["excess"] for r in rows),
                median_ms=median(r["elapsed_ms"] for r in rows), recovered=data["summary"]["recovered"])


if __name__ == "__main__":
    rows = []
    for name in ("desk-live", "desk-confirm"):
        cohort = asyncio.run(audit(read(name)))
        print(name, aggregate(cohort, "live"))
        rows.extend(cohort)
    print("Both versions", aggregate(rows, "live"))
    print("Odoo", audit_journal())
