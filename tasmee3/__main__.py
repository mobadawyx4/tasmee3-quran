"""CLI entrypoint for launching Tasmee3 locally."""

from __future__ import annotations

import argparse
import sys
import threading
import time
import webbrowser

from tasmee3.config import DEFAULT_HOST, DEFAULT_PORT


def _download_model_with_progress() -> int:
    """Download and verify the GGML model, showing a terminal progress bar."""
    from tasmee3.model_manager import ModelManager

    mgr = ModelManager()
    if mgr.is_ready(verify_checksum=True):
        path = mgr.model_path
        size_mb = path.stat().st_size / (1024 * 1024)
        print(f"Model already downloaded and verified: {path} ({size_mb:.1f} MiB)")
        return 0

    last_step = -1
    is_tty = bool(getattr(sys.stdout, "isatty", lambda: False)())

    def _progress(done: int, total: int) -> None:
        nonlocal last_step
        total = total or 1
        pct = min(100.0, done * 100.0 / total)
        if is_tty:
            step = int(pct // 2)
            if step == last_step and done != total:
                return
            last_step = step
            filled = min(50, step)
            bar = "#" * filled + "-" * (50 - filled)
            sys.stdout.write(
                f"\rDownloading model {pct:5.1f}% [{bar}] "
                f"{done / (1024 * 1024):.1f}/{total / (1024 * 1024):.1f} MiB"
            )
            sys.stdout.flush()
        else:
            step = int(pct // 10)
            if step != last_step or done == total:
                last_step = step
                print(
                    f"Downloading model {pct:5.1f}% "
                    f"({done / (1024 * 1024):.1f}/{total / (1024 * 1024):.1f} MiB)",
                    flush=True,
                )

    try:
        path = mgr.ensure_model(progress_callback=_progress)
    except Exception as exc:  # noqa: BLE001
        if is_tty:
            print()
        print(f"Model download failed: {exc}", file=sys.stderr)
        print(
            "Check your internet connection and try again, or download the model manually; "
            "see README troubleshooting.",
            file=sys.stderr,
        )
        return 1
    if is_tty:
        print()
    print(f"Model downloaded, SHA-256 verified, and saved to: {path}")
    return 0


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
    parser.add_argument(
        "--download-model",
        action="store_true",
        help="Download and verify the offline speech model, then exit.",
    )
    args = parser.parse_args(argv)

    if args.download_model:
        return _download_model_with_progress()

    import uvicorn

    from tasmee3.api.app import create_app
    from tasmee3.asr import QuranTranscriber

    transcriber = QuranTranscriber()
    app = create_app(transcriber=transcriber)
    url = f"http://{args.host}:{args.port}"

    # Warm the GGML model in the background so the first live/check request
    # does not pay the checksum + model-load cost.
    threading.Thread(
        target=transcriber.warm_up,
        name="tasmee3-model-warmup",
        daemon=True,
    ).start()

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
