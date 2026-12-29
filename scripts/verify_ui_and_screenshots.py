#!/usr/bin/env python3
"""End-to-end live UI verification and real screenshot capture using headless Firefox."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tasmee3.api.app import create_app
from tasmee3.storage import LocalStorage

OUT_DIR = PROJECT_ROOT / "docs" / "screenshots"
PORT = 8769
BASE_URL = f"http://127.0.0.1:{PORT}"


def capture_firefox(url: str, out_png: Path, width: int = 1024, height: int = 1280) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    prof_base = PROJECT_ROOT / "tmp_eval"
    prof_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ff_prof_", dir=str(prof_base)) as profile_dir:
        cmd = [
            "firefox",
            "--headless",
            "--no-remote",
            "-profile",
            profile_dir,
            f"--window-size={width},{height}",
            "--screenshot",
            str(out_png),
            url,
        ]
        env = dict(os.environ)
        env["MOZ_HEADLESS"] = "1"
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=45, check=False)
        if proc.returncode != 0 or not out_png.exists() or out_png.stat().st_size < 1000:
            raise RuntimeError(
                f"Firefox screenshot failed for {url}: rc={proc.returncode}, stderr={proc.stderr[:400]}"
            )


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = PROJECT_ROOT / "tmp_eval" / "ui_verify.db"
    db_path.unlink(missing_ok=True)

    app = create_app(storage=LocalStorage(db_path))
    config = uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        # Wait for server to come up
        for _ in range(40):
            try:
                r = httpx.get(f"{BASE_URL}/api/health", timeout=2.0)
                if r.status_code == 200:
                    print("Server ready:", r.json())
                    break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("Server did not start in time.")

        # 1. Verify real end-to-end check on Al-Baqarah 2:1-5 (shows green + red + yellow naturally!)
        sample_wav = PROJECT_ROOT / "tmp_eval" / "eval_wav" / "Husary_128kbps_s002_1_5.wav"
        if not sample_wav.exists():
            sample_wav = PROJECT_ROOT / "tmp_eval" / "gate1" / "ikhlas_1_4_alafasy.wav"
            surah, start_a, end_a = 112, 1, 4
        else:
            surah, start_a, end_a = 2, 1, 5

        with sample_wav.open("rb") as f:
            check_res = httpx.post(
                f"{BASE_URL}/api/check",
                files={"audio": (sample_wav.name, f.read(), "audio/wav")},
                data={"surah": str(surah), "start_ayah": str(start_a), "end_ayah": str(end_a)},
                timeout=60.0,
            )
        check_res.raise_for_status()
        payload = check_res.json()
        sid = payload["session_id"]
        print(
            f"End-to-end live check OK: session_id={sid}, score={payload['report']['score']}, "
            f"counts={payload['report']['counts']}"
        )

        # 2. Also check a second sample (missing ayah in Al-Fatiha 1:1-4) so History has multiple entries
        missing_wav = PROJECT_ROOT / "tmp_eval" / "eval_wav" / "mistake_0.wav"
        if missing_wav.exists():
            with missing_wav.open("rb") as f:
                r2 = httpx.post(
                    f"{BASE_URL}/api/check",
                    files={"audio": (missing_wav.name, f.read(), "audio/wav")},
                    data={"surah": "1", "start_ayah": "1", "end_ayah": "4"},
                    timeout=60.0,
                )
                r2.raise_for_status()
                print(f"Second live check OK: score={r2.json()['report']['score']}")

        # 3. Capture real screenshots via headless Firefox
        targets = [
            (f"{BASE_URL}/?theme=dark", OUT_DIR / "main-dark.png", 1000, 1080),
            (f"{BASE_URL}/?theme=light", OUT_DIR / "main-light.png", 1000, 1080),
            (f"{BASE_URL}/?theme=dark&session={sid}", OUT_DIR / "results-dark.png", 1000, 1950),
            (f"{BASE_URL}/?theme=light&session={sid}", OUT_DIR / "results-light.png", 1000, 1950),
        ]
        for url, out_png, w, h in targets:
            print(f"Capturing {out_png.name} from {url} ...")
            capture_firefox(url, out_png, width=w, height=h)
            print(f"  Saved {out_png} ({out_png.stat().st_size} bytes)")

    finally:
        server.should_exit = True
        thread.join(timeout=5)
        db_path.unlink(missing_ok=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
