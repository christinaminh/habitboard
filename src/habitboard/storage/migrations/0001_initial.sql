CREATE TABLE household (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL,
    time_zone TEXT NOT NULL,
    day_reset TEXT NOT NULL,
    locale TEXT NOT NULL,
    week_start INTEGER NOT NULL CHECK (week_start BETWEEN 0 AND 6)
) STRICT;

CREATE TABLE people (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    color TEXT NOT NULL,
    avatar TEXT NOT NULL CHECK (json_valid(avatar)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    archived_at TEXT
) STRICT;

CREATE TABLE habits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER REFERENCES people (id), -- NULL means shared
    name TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    archived_on TEXT
) STRICT;

CREATE INDEX habits_by_owner ON habits (owner_id);

-- Schedules and goals are JSON so that new kinds do not need a schema change.
CREATE TABLE habit_rules (
    habit_id INTEGER NOT NULL REFERENCES habits (id),
    effective_from TEXT NOT NULL,
    schedule TEXT NOT NULL CHECK (json_valid(schedule)),
    goal TEXT NOT NULL CHECK (json_valid(goal)),
    PRIMARY KEY (habit_id, effective_from)
) STRICT, WITHOUT ROWID;

CREATE TABLE completions (
    id TEXT PRIMARY KEY, -- chosen by the client, so a retry cannot count twice
    habit_id INTEGER NOT NULL REFERENCES habits (id),
    person_id INTEGER NOT NULL REFERENCES people (id),
    habit_day TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    cancelled_at TEXT
) STRICT;

CREATE INDEX completions_by_day ON completions (habit_id, habit_day);
CREATE INDEX completions_by_person ON completions (person_id);
