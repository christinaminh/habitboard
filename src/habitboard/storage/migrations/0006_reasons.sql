-- A null topic means it is found from the habit's name.
ALTER TABLE habits ADD COLUMN topic TEXT;
ALTER TABLE habits ADD COLUMN why TEXT NOT NULL DEFAULT '';
