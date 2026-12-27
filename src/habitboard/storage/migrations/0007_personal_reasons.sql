-- Everyone has their own reason for a habit, also for a shared one.
CREATE TABLE habit_reasons (
    habit_id INTEGER NOT NULL REFERENCES habits (id),
    person_id INTEGER NOT NULL REFERENCES people (id),
    why TEXT NOT NULL,
    PRIMARY KEY (habit_id, person_id)
) STRICT, WITHOUT ROWID;

INSERT INTO habit_reasons (habit_id, person_id, why)
SELECT habits.id, people.id, habits.why
FROM habits JOIN people ON habits.owner_id IS NULL OR habits.owner_id = people.id
WHERE habits.why <> '';

ALTER TABLE habits DROP COLUMN why;
