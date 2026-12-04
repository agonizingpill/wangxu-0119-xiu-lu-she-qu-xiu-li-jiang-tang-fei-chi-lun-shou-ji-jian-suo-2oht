CREATE TABLE notebook_entries (
    id INTEGER PRIMARY KEY,
    notebook TEXT NOT NULL,
    version INTEGER NOT NULL,
    specimen TEXT NOT NULL REFERENCES specimens(serial),
    theme TEXT NOT NULL,
    title TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    source_line INTEGER NOT NULL,
    minutes INTEGER NOT NULL,
    author TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','approved','withdrawn')),
    reviewer TEXT,
    UNIQUE(notebook,version)
);
CREATE INDEX teaching_approved_versions ON notebook_entries(notebook,status,version);
