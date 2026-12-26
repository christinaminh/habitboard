"""Command-line entry point."""

import argparse
import sys
import tempfile
from pathlib import Path

from habitboard.config import ConfigError, load_config
from habitboard.demo import load_demo
from habitboard.server import Server
from habitboard.service import BoardService
from habitboard.storage.database import Database, DatabaseError
from habitboard.storage.store import Store


def main() -> None:
    parser = argparse.ArgumentParser(prog="habitboard", description="Run the Habitboard server.")
    parser.add_argument("--config", type=Path, help="settings file (see config.example.yaml)")
    parser.add_argument("--host", help="address to listen on")
    parser.add_argument("--port", type=int, help="port to listen on")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="show a made-up household; changes are lost when the server stops",
    )
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        host, port = args.host or config.host, args.port or config.port
        if args.demo:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                database = Database(Path(folder) / "demo.db")
                database.migrate()
                load_demo(Store(database))
                _serve(database, host, port)
        else:
            database = Database(config.database_path)
            database.migrate()
            _serve(database, host, port)
    except (ConfigError, DatabaseError) as error:
        sys.exit(f"habitboard: {error}")


def _serve(database: Database, host: str, port: int) -> None:
    print(f"Habitboard is at http://{host}:{port}", flush=True)
    Server(BoardService(Store(database)), host, port).run()


if __name__ == "__main__":
    main()
