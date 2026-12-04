CREATE TABLE editions (
    code TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK(state IN ('shadow','active','obsolete')),
    previous TEXT REFERENCES editions(code),
    generation INTEGER NOT NULL DEFAULT 0,
    mean_rr REAL,
    benchmark_digest TEXT
);
CREATE UNIQUE INDEX single_current_edition ON editions(state) WHERE state='active';
CREATE TABLE edition_entries (
    edition TEXT NOT NULL REFERENCES editions(code),
    entry INTEGER NOT NULL REFERENCES notebook_entries(id),
    specimen_revision INTEGER NOT NULL,
    PRIMARY KEY(edition,entry)
);
CREATE TABLE edition_terms (
    edition TEXT NOT NULL,
    entry INTEGER NOT NULL,
    token TEXT NOT NULL,
    weight REAL NOT NULL,
    FOREIGN KEY(edition,entry) REFERENCES edition_entries(edition,entry),
    PRIMARY KEY(edition,entry,token)
);
CREATE TABLE gold_questions (
    id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    contact INTEGER NOT NULL CHECK(contact IN (0,1)),
    expected TEXT NOT NULL REFERENCES specimens(serial)
);
CREATE TABLE grade_details (
    edition TEXT NOT NULL REFERENCES editions(code),
    question TEXT NOT NULL REFERENCES gold_questions(id),
    position INTEGER,
    hitset TEXT NOT NULL,
    PRIMARY KEY(edition,question)
);
