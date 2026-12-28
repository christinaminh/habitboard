-- Null for a habit that is not a subtask of another one.
ALTER TABLE habits ADD COLUMN parent_id INTEGER REFERENCES habits (id);
