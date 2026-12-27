ALTER TABLE habits ADD COLUMN time_of_day TEXT NOT NULL DEFAULT 'any';
ALTER TABLE habits ADD COLUMN cue TEXT NOT NULL DEFAULT '';

CREATE TABLE dismissed_suggestions (
    suggestion TEXT PRIMARY KEY,
    dismissed_on TEXT NOT NULL
) STRICT, WITHOUT ROWID;
