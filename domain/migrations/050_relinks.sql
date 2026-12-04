-- Relink (改挂) ledger: a registered correction re-hangs one notebook version on
-- another physical specimen. The code is the stable, retry-safe registration key.
CREATE TABLE relink_orders (
    code TEXT PRIMARY KEY,
    notebook TEXT NOT NULL,
    source_entry INTEGER NOT NULL REFERENCES notebook_entries(id),
    from_specimen TEXT NOT NULL REFERENCES specimens(serial),
    to_specimen TEXT NOT NULL REFERENCES specimens(serial),
    new_entry INTEGER REFERENCES notebook_entries(id),
    state TEXT NOT NULL CHECK(state IN ('registered','signed','published','rejected')),
    reviewer TEXT,
    signoff_revision INTEGER,
    signoff_condition TEXT,
    published_edition TEXT REFERENCES editions(code),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX relink_orders_notebook ON relink_orders(notebook);
CREATE INDEX relink_orders_state ON relink_orders(state);
