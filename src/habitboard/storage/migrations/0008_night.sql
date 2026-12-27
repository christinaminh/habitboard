ALTER TABLE screens ADD COLUMN night_mode TEXT NOT NULL DEFAULT 'dim'
    CHECK (night_mode IN ('on', 'dim', 'off'));
ALTER TABLE screens ADD COLUMN night_starts_at TEXT NOT NULL DEFAULT '22:00';
ALTER TABLE screens ADD COLUMN night_ends_at TEXT NOT NULL DEFAULT '07:00';
