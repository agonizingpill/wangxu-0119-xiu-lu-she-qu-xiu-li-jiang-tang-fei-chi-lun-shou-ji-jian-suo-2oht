CREATE TABLE specimens (
    serial TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    provenance TEXT NOT NULL,
    material TEXT NOT NULL,
    sponsor TEXT NOT NULL,
    condition TEXT NOT NULL CHECK(condition IN ('desktop','display','isolated','retired')),
    revision INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE specimen_labels (
    specimen TEXT NOT NULL REFERENCES specimens(serial),
    word TEXT NOT NULL,
    PRIMARY KEY(specimen, word)
);
CREATE TABLE conservation_log (
    id INTEGER PRIMARY KEY,
    specimen TEXT NOT NULL REFERENCES specimens(serial),
    revision INTEGER NOT NULL,
    verdict TEXT NOT NULL,
    conservator TEXT NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE handling_checks (
    code TEXT PRIMARY KEY,
    specimen TEXT NOT NULL REFERENCES specimens(serial),
    revision INTEGER NOT NULL,
    burr_um INTEGER NOT NULL CHECK(burr_um>=0),
    holder_secure INTEGER NOT NULL CHECK(holder_secure IN(0,1)),
    examiner TEXT NOT NULL,
    note TEXT NOT NULL
);
