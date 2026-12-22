PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS purchase_orders(
 po TEXT PRIMARY KEY, vendor TEXT NOT NULL, sku TEXT NOT NULL,
 ordered INTEGER NOT NULL CHECK (ordered>0), price_cents INTEGER NOT NULL CHECK(price_cents>0)
);
CREATE TABLE IF NOT EXISTS receipts(
 receipt_id INTEGER PRIMARY KEY, po TEXT NOT NULL REFERENCES purchase_orders(po),
 qty INTEGER NOT NULL CHECK(qty>=0)
);
CREATE VIEW IF NOT EXISTS matching AS
 SELECT p.*,COALESCE(sum(r.qty),0) received FROM purchase_orders p
 LEFT JOIN receipts r ON p.po=r.po GROUP BY p.po;
CREATE TABLE IF NOT EXISTS cases(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, raw_text TEXT NOT NULL, fields TEXT NOT NULL,
 scores TEXT NOT NULL, flags TEXT NOT NULL, vendor_key TEXT NOT NULL, inv_key TEXT NOT NULL,
 po_key TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('Open','Approved','Rejected')),
 revision INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS duplicate_lookup ON cases(vendor_key,inv_key,state);
CREATE UNIQUE INDEX IF NOT EXISTS one_invoice ON cases(vendor_key,inv_key) WHERE state='Approved';
CREATE UNIQUE INDEX IF NOT EXISTS one_order ON cases(po_key) WHERE state='Approved';
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id), action TEXT NOT NULL,
 note TEXT NOT NULL, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, snapshot TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS immutable_history_update BEFORE UPDATE ON events
 BEGIN SELECT RAISE(ABORT,'Event history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS immutable_history_delete BEFORE DELETE ON events
 BEGIN SELECT RAISE(ABORT,'Event history is append-only'); END;
