"""CLI entrypoint for launching Tasmee3 locally."""

from __future__ import annotations

import argparse
import threading
import time
import webbrowser

import uvicorn

from tasmee3.api.app import create_app
from tasmee3.config import DEFAULT_HOST, DEFAULT_PORT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tasmee3",
        description="Tasmee3 (سمّع) — Offline Quran recitation checker.",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"Bind host (default: {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Bind port (default: {DEFAULT_PORT})")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the web browser on startup.",
    )
    args = parser.parse_args(argv)

    app = create_app()
    url = f"http://{args.host}:{args.port}"

    if not args.no_browser:
        def _open() -> None:
            time.sleep(0.8)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    print(f"Tasmee3 (سمّع) running locally at {url}")
    print("All audio processing happens offline on your device.")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
