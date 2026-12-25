CREATE TABLE IF NOT EXISTS orders (
    code TEXT PRIMARY KEY,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invoices (
    id TEXT PRIMARY KEY,
    digest TEXT NOT NULL UNIQUE,
    business_key TEXT NOT NULL,
    file_name TEXT NOT NULL,
    mime TEXT NOT NULL,
    source BYTEA NOT NULL,
    reader TEXT NOT NULL,
    raw_data TEXT NOT NULL,
    document TEXT NOT NULL,
    findings TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('review','approved','posted','rejected')),
    created TEXT NOT NULL,
    note TEXT,
    reviewed TEXT,
    posted TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_live_invoice
    ON invoices (business_key) WHERE status <> 'rejected';
CREATE TABLE IF NOT EXISTS bills (
    receipt TEXT PRIMARY KEY,
    business_key TEXT NOT NULL UNIQUE,
    invoice_id TEXT NOT NULL UNIQUE REFERENCES invoices(id),
    supplier TEXT NOT NULL,
    number TEXT NOT NULL,
    total NUMERIC(16,2) NOT NULL CHECK(total > 0),
    currency TEXT NOT NULL CHECK(currency = 'INR'),
    created TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_claims (
    code TEXT PRIMARY KEY REFERENCES orders(code),
    invoice_id TEXT NOT NULL UNIQUE REFERENCES invoices(id)
);
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL REFERENCES invoices(id),
    created TEXT NOT NULL,
    report TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS investigation_history ON investigations(invoice_id, created);
