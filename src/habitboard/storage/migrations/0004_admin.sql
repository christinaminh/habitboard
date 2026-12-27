CREATE TABLE admin (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    password_hash TEXT NOT NULL
) STRICT;

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY, -- a copied database cannot be used to log in
    expires_at TEXT NOT NULL
) STRICT, WITHOUT ROWID;

-- Uploaded pictures, named by the hash of their content.
CREATE TABLE images (
    id TEXT PRIMARY KEY,
    png BLOB NOT NULL
) STRICT;
