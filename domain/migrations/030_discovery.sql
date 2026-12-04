CREATE TABLE searches (
    id INTEGER PRIMARY KEY,
    edition TEXT NOT NULL REFERENCES editions(code),
    query TEXT NOT NULL,
    contact INTEGER NOT NULL CHECK(contact IN (0,1)),
    focus TEXT,
    limit_rows INTEGER NOT NULL CHECK(limit_rows>0)
);
CREATE TABLE search_hits (
    search INTEGER NOT NULL REFERENCES searches(id),
    entry INTEGER NOT NULL REFERENCES notebook_entries(id),
    rank INTEGER NOT NULL CHECK(rank>0),
    score REAL NOT NULL,
    specimen_revision INTEGER NOT NULL,
    PRIMARY KEY(search,entry),
    UNIQUE(search,rank)
);
