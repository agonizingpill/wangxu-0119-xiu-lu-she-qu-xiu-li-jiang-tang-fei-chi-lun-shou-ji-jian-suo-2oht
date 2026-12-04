CREATE TABLE lesson_kits (
    code TEXT PRIMARY KEY,
    search INTEGER NOT NULL REFERENCES searches(id),
    room TEXT NOT NULL,
    audience TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('view','touch')),
    capacity INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('assembled','used','cancelled')),
    teacher TEXT,
    witness TEXT UNIQUE
);
CREATE TABLE kit_entries (
    kit TEXT NOT NULL REFERENCES lesson_kits(code),
    entry INTEGER NOT NULL REFERENCES notebook_entries(id),
    specimen_revision INTEGER NOT NULL,
    PRIMARY KEY(kit,entry)
);
CREATE TABLE teaching_observations (
    kit TEXT NOT NULL,
    entry INTEGER NOT NULL,
    reaction TEXT NOT NULL CHECK(reaction IN ('clear','confusing','skipped')),
    note TEXT NOT NULL,
    FOREIGN KEY(kit,entry) REFERENCES kit_entries(kit,entry),
    PRIMARY KEY(kit,entry)
);
