BEGIN TRANSACTION;
CREATE TABLE admin (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    password_hash TEXT NOT NULL
) STRICT;
INSERT INTO "admin" VALUES(1,'hash');
CREATE TABLE completions (
    id TEXT PRIMARY KEY, -- chosen by the client, so a retry cannot count twice
    habit_id INTEGER NOT NULL REFERENCES habits (id),
    person_id INTEGER NOT NULL REFERENCES people (id),
    habit_day TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    cancelled_at TEXT
) STRICT;
INSERT INTO "completions" VALUES('stretch-0',1,1,'2026-06-01','2026-06-01T09:00:00.000Z',1,NULL);
INSERT INTO "completions" VALUES('water-0',2,2,'2026-06-01','2026-06-01T09:00:00.000Z',4,NULL);
INSERT INTO "completions" VALUES('stretch-1',1,1,'2026-06-02','2026-06-02T09:00:00.000Z',1,NULL);
INSERT INTO "completions" VALUES('water-1',2,2,'2026-06-02','2026-06-02T09:00:00.000Z',4,NULL);
INSERT INTO "completions" VALUES('stretch-2',1,1,'2026-06-03','2026-06-03T09:00:00.000Z',1,NULL);
INSERT INTO "completions" VALUES('water-2',2,2,'2026-06-03','2026-06-03T09:00:00.000Z',4,NULL);
INSERT INTO "completions" VALUES('plants-0',3,2,'2026-06-01','2026-06-03T09:00:00.000Z',1,'2026-06-03T09:00:00.000Z');
INSERT INTO "completions" VALUES('plants-1',3,1,'2026-06-01','2026-06-03T09:00:00.000Z',1,NULL);
CREATE TABLE dismissed_suggestions (
    suggestion TEXT PRIMARY KEY,
    dismissed_on TEXT NOT NULL
) STRICT, WITHOUT ROWID;
CREATE TABLE habit_reasons (
    habit_id INTEGER NOT NULL REFERENCES habits (id),
    person_id INTEGER NOT NULL REFERENCES people (id),
    why TEXT NOT NULL,
    PRIMARY KEY (habit_id, person_id)
) STRICT, WITHOUT ROWID;
INSERT INTO "habit_reasons" VALUES(1,1,'To feel well');
CREATE TABLE habit_rules (
    habit_id INTEGER NOT NULL REFERENCES habits (id),
    effective_from TEXT NOT NULL,
    schedule TEXT NOT NULL CHECK (json_valid(schedule)),
    goal TEXT NOT NULL CHECK (json_valid(goal)),
    PRIMARY KEY (habit_id, effective_from)
) STRICT, WITHOUT ROWID;
INSERT INTO "habit_rules" VALUES(1,'2026-06-01','{"kind": "daily"}','{"kind": "checkbox"}');
INSERT INTO "habit_rules" VALUES(2,'2026-06-01','{"kind": "weekdays", "days": [0, 2]}','{"kind": "count", "target": 8, "unit": "glasses"}');
INSERT INTO "habit_rules" VALUES(3,'2026-06-01','{"kind": "times_per_week", "times": 2, "week_start": 0}','{"kind": "checkbox"}');
CREATE TABLE habits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER REFERENCES people (id), -- NULL means shared
    name TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    archived_on TEXT
, time_of_day TEXT NOT NULL DEFAULT 'any', cue TEXT NOT NULL DEFAULT '', small_step TEXT NOT NULL DEFAULT '', topic TEXT, parent_id INTEGER REFERENCES habits (id)) STRICT;
INSERT INTO "habits" VALUES(1,1,'Stretch','',0,NULL,'morning','After breakfast','One stretch','nature',NULL);
INSERT INTO "habits" VALUES(2,2,'Water','',0,NULL,'any','','',NULL,3);
INSERT INTO "habits" VALUES(3,NULL,'Plants','',0,NULL,'any','','',NULL,NULL);
CREATE TABLE household (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL,
    time_zone TEXT NOT NULL,
    day_reset TEXT NOT NULL,
    locale TEXT NOT NULL,
    week_start INTEGER NOT NULL CHECK (week_start BETWEEN 0 AND 6)
) STRICT;
INSERT INTO "household" VALUES(1,'Demo household','Europe/London','03:00','en-US',6);
CREATE TABLE images (
    id TEXT PRIMARY KEY,
    png BLOB NOT NULL
) STRICT;
INSERT INTO "images" VALUES('abc',X'00');
CREATE TABLE people (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    color TEXT NOT NULL,
    avatar TEXT NOT NULL CHECK (json_valid(avatar)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    archived_at TEXT
, joined_on TEXT) STRICT;
INSERT INTO "people" VALUES(1,'Ada','#336699','{"kind": "emoji", "value": "\ud83e\udd8a"}',0,NULL,NULL);
INSERT INTO "people" VALUES(2,'Bo','#993366','{"kind": "initial", "value": ""}',0,NULL,'2026-06-02');
CREATE TABLE screens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    default_person_id INTEGER REFERENCES people (id), -- NULL shows everyone
    idle_seconds INTEGER NOT NULL CHECK (idle_seconds > 0)
, night_mode TEXT NOT NULL DEFAULT 'dim'
    CHECK (night_mode IN ('on', 'dim', 'off')), night_starts_at TEXT NOT NULL DEFAULT '22:00', night_ends_at TEXT NOT NULL DEFAULT '07:00') STRICT;
INSERT INTO "screens" VALUES(1,'kitchen','Kitchen',1,90,'off','21:30','06:00');
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY, -- a copied database cannot be used to log in
    expires_at TEXT NOT NULL
) STRICT, WITHOUT ROWID;
CREATE INDEX habits_by_owner ON habits (owner_id);
CREATE INDEX completions_by_day ON completions (habit_id, habit_day);
CREATE INDEX completions_by_person ON completions (person_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('people',2);
INSERT INTO "sqlite_sequence" VALUES('habits',3);
INSERT INTO "sqlite_sequence" VALUES('screens',1);
COMMIT;
PRAGMA user_version = 9;
