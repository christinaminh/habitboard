CREATE TABLE screens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    default_person_id INTEGER REFERENCES people (id), -- NULL shows everyone
    idle_seconds INTEGER NOT NULL CHECK (idle_seconds > 0)
) STRICT;
