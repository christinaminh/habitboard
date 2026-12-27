"""Command-line entry point."""

import argparse
import getpass
import sys
import tempfile
from pathlib import Path

from habitboard.auth import MIN_PASSWORD_LENGTH, hash_password
from habitboard.config import ConfigError, load_config
from habitboard.demo import load_demo
from habitboard.server import Server
from habitboard.service import BoardService
from habitboard.storage.database import Database, DatabaseError
from habitboard.storage.store import Store

DEMO_PASSWORD = "demo-password"


def main() -> None:
    parser = argparse.ArgumentParser(prog="habitboard", description="Run the Habitboard server.")
    parser.add_argument("--config", type=Path, help="settings file (see config.example.yaml)")
    parser.add_argument("--host", help="address to listen on")
    parser.add_argument("--port", type=int, help="port to listen on")
    parser.add_argument(
        "--demo",
        action="store_true",
        help=f"show a made-up household; changes are lost when the server stops, and the admin "
        f"password is {DEMO_PASSWORD}",
    )
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="ask for a new admin password, save it and stop",
    )
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        host, port = args.host or config.host, args.port or config.port
        if args.demo:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                database = Database(Path(folder) / "demo.db")
                database.migrate()
                store = Store(database)
                store.save_password_hash(hash_password(DEMO_PASSWORD))
                load_demo(store)
                _serve(database, host, port)
        else:
            database = Database(config.database_path)
            database.migrate()
            if args.reset_password:
                _reset_password(Store(database))
            else:
                _serve(database, host, port)
    except (ConfigError, DatabaseError) as error:
        sys.exit(f"habitboard: {error}")


def _reset_password(store: Store) -> None:
    if store.household() is None:
        sys.exit("habitboard: set up the household in a browser first")
    password = getpass.getpass("New admin password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"habitboard: use at least {MIN_PASSWORD_LENGTH} characters")
    if getpass.getpass("Again: ") != password:
        sys.exit("habitboard: the passwords are different")
    store.save_password_hash(hash_password(password))
    print("Password changed. Every device has been logged out.")


def _serve(database: Database, host: str, port: int) -> None:
    print(f"Habitboard is at http://{host}:{port}", flush=True)
    Server(BoardService(Store(database)), host, port).run()


if __name__ == "__main__":
    main()
