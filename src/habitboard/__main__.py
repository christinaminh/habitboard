"""Command-line entry point."""

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="habitboard", description="Run the Habitboard server.")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on")
    parser.add_argument("--port", type=int, default=8080, help="port to listen on")
    args = parser.parse_args()
    uvicorn.run("habitboard.api.app:create_app", factory=True, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
