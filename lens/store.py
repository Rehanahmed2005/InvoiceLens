"""PostgreSQL is the default. SQLite uses the same schema for the portable demo and isolated tests."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .checks import Invoice, Order, identifier, order_totals, vendor

ROOT = Path(__file__).resolve().parent.parent


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return uuid4().hex


def row_dict(cursor, row):
    return {desc[0]: value for desc, value in zip(cursor.description, row)}


class Store:
    def __init__(self, url):
        self.sqlite = url.startswith("sqlite:///")
        self.url = url.removeprefix("sqlite:///")

    @contextmanager
    def transaction(self):
        if self.sqlite:
            conn = sqlite3.connect(self.url, timeout=10)
            conn.row_factory = row_dict
            conn.execute("PRAGMA foreign_keys = ON")
        else:
            import psycopg
            from psycopg.rows import dict_row
            conn = psycopg.connect(self.url, row_factory=dict_row)

        try:
            with conn:
                def query(sql, *args):
                    return conn.execute(sql if self.sqlite else sql.replace("?", "%s"), args)
                yield query
        finally:
            conn.close()

    def setup(self, orders):
        with self.transaction() as query:
            for sql in (ROOT / "lens/schema.sql").read_text().split(";"):
                if sql.strip():
                    query(sql)
            for order in orders:
                query("INSERT INTO orders(code,body) VALUES(?,?) ON CONFLICT DO NOTHING",
                      identifier(order.po), order.model_dump_json())
            # Upgrade existing demo databases without changing any receipts.
            for item in query("SELECT id, document FROM invoices WHERE status IN ('approved','posted')").fetchall():
                code = identifier(json.loads(item["document"])["po"])
                if code:
                    self.claim(query, code, item["id"])

    @staticmethod
    def claim(query, code, invoice_id):
        return query("""INSERT INTO order_claims(code,invoice_id) VALUES(?,?)
                        ON CONFLICT DO NOTHING RETURNING code""", code, invoice_id).fetchone()

    def invoice(self, invoice_id):
        with self.transaction() as query:
            return query("SELECT id,document,findings,status FROM invoices WHERE id=?", invoice_id).fetchone()

    def latest(self, invoice_id):
        with self.transaction() as query:
            row = query("SELECT report FROM investigations WHERE invoice_id=? ORDER BY created DESC LIMIT 1",
                        invoice_id).fetchone()
        return json.loads(row["report"]) if row else None

    def supplier_orders(self, supplier):
        with self.transaction() as query:
            rows = query("SELECT body FROM orders ORDER BY code").fetchall()
        return [o for r in rows if vendor((o := Order.model_validate_json(r["body"])).supplier) == vendor(supplier)]

    def related_bills(self, invoice_id, po):
        item = self.invoice(invoice_id)
        if not item:
            return None
        doc = Invoice.model_validate_json(item["document"])
        with self.transaction() as query:
            rows = query("""SELECT b.receipt,i.document,c.code FROM bills b JOIN invoices i ON i.id=b.invoice_id
                            LEFT JOIN order_claims c ON c.invoice_id=i.id WHERE i.id<>? ORDER BY b.created DESC""",
                         invoice_id).fetchall()
        matches = []
        for row in rows:
            other = Invoice.model_validate_json(row["document"])
            if not vendor(doc.supplier) or vendor(doc.supplier) != vendor(other.supplier):
                continue
            by = []
            if identifier(doc.number) and identifier(doc.number) == identifier(other.number):
                by.append("number")
            if identifier(po) and identifier(po) == row["code"]:
                by.append("order")
            if doc.total and doc.date and doc.date == other.date and doc.total == other.total:
                by.append("date and amount")
            if by:
                matches.append(dict(number=other.number, receipt=row["receipt"], total=other.total, by=by))
        return matches[:5]

    def order(self, po):
        with self.transaction() as query:
            row = query("SELECT body FROM orders WHERE code=?", identifier(po)).fetchone()
        return Order.model_validate_json(row["body"]) if row else None

    def source(self, invoice_id):
        with self.transaction() as query:
            return query("SELECT source,mime FROM invoices WHERE id=?", invoice_id).fetchone()

    def workspace(self):
        with self.transaction() as query:
            orders = [Order.model_validate_json(r["body"]) for r in query("SELECT body FROM orders ORDER BY code DESC")]
            invoices = query("""SELECT id,file_name,reader,document,findings,status,created,note,reviewed,posted
                                FROM invoices ORDER BY created DESC""").fetchall()
            bills = query("""SELECT receipt,invoice_id,supplier,number,total,currency,created
                             FROM bills ORDER BY created DESC""").fetchall()
            runs = query("SELECT invoice_id,report FROM investigations ORDER BY created DESC").fetchall()
        latest = {}
        for run in runs:
            if run["invoice_id"] not in latest:
                latest[run["invoice_id"]] = json.loads(run["report"])
        for record in invoices:
            record["document"] = json.loads(record["document"])
            record["findings"] = json.loads(record["findings"])
            record["investigation"] = latest.get(record["id"])
        for bill in bills:
            bill["total"] = f"{bill['total']:.2f}"
        return dict(invoices=invoices, orders=[o.model_dump() | order_totals(o) for o in orders], bills=bills)

    def find(self, digest):
        with self.transaction() as query:
            return query("SELECT id FROM invoices WHERE digest=?", digest).fetchone()

    def save(self, digest, key, filename, mime, data, reader, raw, doc, issues):
        with self.transaction() as query:
            row = query("""INSERT INTO invoices(id,digest,business_key,file_name,mime,source,reader,
                           raw_data,document,findings,status,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                           ON CONFLICT DO NOTHING RETURNING id""", uid(), digest, key, filename, mime,
                        data, reader, raw.model_dump_json(), doc.model_dump_json(), json.dumps(issues),
                        "review" if issues else "approved", now()).fetchone()
            if row:
                if not issues and not self.claim(query, identifier(doc.po), row["id"]):
                    issues.append(dict(code="duplicate", blocked=True, row=None,
                                       message="Another bill already claims this order. Check accounting."))
                    query("UPDATE invoices SET status='review', findings=? WHERE id=?", json.dumps(issues), row["id"])
                return row["id"], False
            row = query("""SELECT id FROM invoices WHERE digest=? OR
                           (business_key=? AND status <> 'rejected') ORDER BY created DESC LIMIT 1""",
                        digest, key).fetchone()
            return row["id"], True

    def record_run(self, invoice_id, report, release=False):
        """Apply a verified clean result only to an unchanged, pending review."""
        with self.transaction() as query:
            item = query("""UPDATE invoices SET status=status WHERE id=? AND status='review'
                            RETURNING document,findings""", invoice_id).fetchone()
            if not item:
                return False
            if release:
                findings = json.loads(item["findings"])
                if [f["code"] for f in findings] != ["pending"]:
                    return False
                code = identifier(json.loads(item["document"])["po"])
                if not self.claim(query, code, invoice_id):
                    return False
                query("UPDATE invoices SET status='approved',findings='[]' WHERE id=?", invoice_id)
            query("INSERT INTO investigations(id,invoice_id,created,report) VALUES(?,?,?,?)",
                  report["id"], invoice_id, now(), json.dumps(report))
            return True

    def decide(self, invoice_id, approve, note, confirmation=None):
        with self.transaction() as query:
            item = query("""UPDATE invoices SET status=status WHERE id=? AND status='review'
                            RETURNING document,findings""", invoice_id).fetchone()
            if not item:
                return False
            if approve:
                last = query("SELECT report FROM investigations WHERE invoice_id=? ORDER BY created DESC LIMIT 1",
                             invoice_id).fetchone()
                run = json.loads(last["report"]) if last else {}
                code = identifier(json.loads(item["document"])["po"])
                if run.get("outcome") == "duplicate" or any(
                        e["facts"].get("matches") for e in run.get("evidence", [])):
                    return False
                if any(x["blocked"] for x in json.loads(item["findings"])):
                    if not confirmation or confirmation != run.get("id") or run["outcome"] not in ("link", "alias"):
                        return False
                    code = identifier(run["po"])
                if not self.claim(query, code, invoice_id):
                    return False
            return query("""UPDATE invoices SET status=?,note=?,reviewed=? WHERE id=? AND status='review'
                            RETURNING id""", "approved" if approve else "rejected", note, now(), invoice_id).fetchone() is not None

    def for_submission(self, invoice_id):
        with self.transaction() as query:
            return query("""SELECT id,business_key,document FROM invoices WHERE id=?
                            AND status IN ('approved','posted')""", invoice_id).fetchone()

    def receipt(self, key):
        with self.transaction() as query:
            return query("SELECT receipt,invoice_id,created FROM bills WHERE business_key=?", key).fetchone()

    def add_bill(self, item):
        invoice = Invoice.model_validate_json(item["document"])
        with self.transaction() as query:
            return query("""INSERT INTO bills(receipt,business_key,invoice_id,supplier,number,total,currency,created)
                            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING receipt,invoice_id,created""",
                         "BL-" + uid()[:10].upper(), item["business_key"], item["id"], invoice.supplier,
                         invoice.number, invoice.total, invoice.currency, now()).fetchone()

    def mark_posted(self, item):
        with self.transaction() as query:
            query("UPDATE invoices SET status='posted',posted=? WHERE id=? AND status='approved'",
                  item["created"], item["invoice_id"])
