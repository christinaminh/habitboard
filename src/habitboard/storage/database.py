"""SQLite connections, migrations and safe copies."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


class DatabaseError(Exception):
    """The database cannot be used by this version of Habitboard."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str


def load_migrations() -> list[Migration]:
    """Return the bundled migrations in order."""
    migrations = []
    for file in resources.files("habitboard.storage").joinpath("migrations").iterdir():
        if match := re.fullmatch(r"(\d{4})_(\w+)\.sql", file.name):
            migrations.append(Migration(int(match[1]), match[2], file.read_text("utf-8")))
    migrations.sort(key=lambda m: m.version)
    if [m.version for m in migrations] != list(range(1, len(migrations) + 1)):
        raise DatabaseError("migrations must be numbered 1, 2, 3 and so on, without gaps")
    return migrations


class Database:
    """A SQLite file. Each unit of work uses its own connection, so threads never share one."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Open a consistent, read-only view."""
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA query_only = ON")
            connection.execute("BEGIN")
            yield connection

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """Open a transaction that commits on success and rolls back on an error."""
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                connection.execute("ROLLBACK")
                raise
            connection.execute("COMMIT")

    def migrate(self, migrations: list[Migration] | None = None) -> None:
        """Upgrade to the newest schema, first copying a database that already has data."""
        migrations = load_migrations() if migrations is None else migrations
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            current = self._version(connection)
            if current > len(migrations):
                raise DatabaseError(
                    f"{self.path} was created by a newer version of Habitboard "
                    f"(schema {current}, but this version supports up to {len(migrations)})"
                )
            pending = migrations[current:]
            if current and pending:
                self.copy_to(self.path.with_name(f"{self.path.name}.before-v{pending[-1].version}"))
            for migration in pending:
                try:
                    connection.executescript(
                        f"BEGIN IMMEDIATE;\n{migration.sql}\n"
                        f"PRAGMA user_version = {migration.version};\nCOMMIT;"
                    )
                except sqlite3.Error as error:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise DatabaseError(
                        f"migration {migration.version} ({migration.name}) failed: {error}"
                    ) from error

    def copy_to(self, target: Path) -> None:
        """Write a consistent copy with SQLite's backup API. Never copy the live file directly."""
        partial = target.with_name(f"{target.name}.partial")
        partial.unlink(missing_ok=True)
        with closing(self._connect()) as source, closing(sqlite3.connect(partial)) as copy:
            source.backup(copy)
            # One file on its own, without WAL files next to it.
            copy.execute("PRAGMA journal_mode = DELETE")
            if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise DatabaseError(f"the copy of {self.path} is damaged")
        partial.chmod(0o600)
        partial.replace(target)

    def version(self) -> int:
        """Return the schema version, or 0 for an empty database."""
        with self.read() as connection:
            return self._version(connection)

    @staticmethod
    def _version(connection: sqlite3.Connection) -> int:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        # In WAL mode, FULL is what makes a commit survive a power cut.
        connection.execute("PRAGMA synchronous = FULL")
        return connection
