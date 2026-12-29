#!/usr/bin/env python3
"""Capture light & dark screenshots for the Adhkar section, Daily Wird home card, and reminder settings."""

from __future__ import annotations

from datetime import date, timedelta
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

from tasmee3.adhkar import get_adhkar_corpus
from tasmee3.api.app import create_app
from tasmee3.storage import LocalStorage

OUT_DIR = PROJECT_ROOT / "docs" / "screenshots"
PORT = 8779
BASE_URL = f"http://127.0.0.1:{PORT}"


def make_firefox_profile(prof_dir: Path) -> Path:
    prof_dir.mkdir(parents=True, exist_ok=True)
    (prof_dir / "user.js").write_text(
        'user_pref("ui.prefersReducedMotion", 1);\n'
        'user_pref("browser.shell.checkDefaultBrowser", false);\n'
        'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n'
        'user_pref("toolkit.telemetry.enabled", false);\n'
        'user_pref("app.normandy.enabled", false);\n'
        'user_pref("services.settings.server", "");\n'
        'user_pref("network.captive-portal-service.enabled", false);\n'
        'user_pref("network.connectivity-service.enabled", false);\n',
        encoding="utf-8",
    )
    return prof_dir


def capture_firefox(url: str, out_png: Path, prof_dir: Path, width: int = 1040, height: int = 1080) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out_png.unlink(missing_ok=True)
    cmd = [
        "firefox",
        "--headless",
        "--no-remote",
        "-profile",
        str(prof_dir),
        f"--window-size={width},{height}",
        "--screenshot",
        str(out_png),
        url,
    ]
    env = dict(os.environ)
    env["MOZ_HEADLESS"] = "1"
    last_err = ""
    for _ in range(2):
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=40, check=False)
            min_bytes = 100 if url == "about:blank" else 1000
            if proc.returncode == 0 and out_png.exists() and out_png.stat().st_size >= min_bytes:
                return
            last_err = f"rc={proc.returncode}, stderr={proc.stderr[:300]}"
        except subprocess.TimeoutExpired:
            last_err = "timeout after 40s"
            time.sleep(0.5)
    raise RuntimeError(f"Firefox screenshot failed for {url}: {last_err}")


def full_counts(cat_id: str) -> dict[str, int]:
    cat = get_adhkar_corpus().get_category(cat_id)
    return {str(it.index): it.count for it in cat.items}


def main() -> int:
    prof_base = PROJECT_ROOT / "tmp_eval"
    prof_base.mkdir(parents=True, exist_ok=True)
    db_path = prof_base / "adhkar_shots.db"
    db_path.unlink(missing_ok=True)

    db = LocalStorage(db_path)
    today = date.today()
    today_str = today.isoformat()

    # Seed 3 previous consecutive full-wird days + today's morning done (so active streak = 3 days!)
    morning_all = full_counts("morning")
    evening_all = full_counts("evening")
    for back in (3, 2, 1):
        d = (today - timedelta(days=back)).isoformat()
        db.save_adhkar_progress(day_date=d, category_id="morning", current_index=23, counts=morning_all, completed=True)
        db.save_adhkar_progress(day_date=d, category_id="evening", current_index=21, counts=evening_all, completed=True)

    # Today: morning completed, after_prayer completed, sleep in progress at index 7 (سُبْحَانَ اللَّهِ, 12/33 -> 21 remaining)
    db.save_adhkar_progress(day_date=today_str, category_id="morning", current_index=23, counts=morning_all, completed=True)
    db.save_adhkar_progress(day_date=today_str, category_id="after_prayer", current_index=7, counts=full_counts("after_prayer"), completed=True)
    sleep_cat = get_adhkar_corpus().get_category("sleep")
    sleep_partial = {str(it.index): it.count for it in sleep_cat.items[:7]}
    sleep_partial["7"] = 12  # 12 of 33 tapped -> 21 remaining
    db.save_adhkar_progress(day_date=today_str, category_id="sleep", current_index=7, counts=sleep_partial, completed=False)

    app = create_app(storage=db)
    config = uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        for _ in range(40):
            try:
                if httpx.get(f"{BASE_URL}/api/health", timeout=2.0).status_code == 200:
                    break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("Server did not start.")

        with tempfile.TemporaryDirectory(prefix="ff_adhkar_", dir=str(prof_base)) as shared_prof:
            prof_dir = make_firefox_profile(Path(shared_prof))
            probe = prof_base / "ff_probe.png"
            capture_firefox("about:blank", probe, prof_dir, width=320, height=240)
            probe.unlink(missing_ok=True)

            shots = [
                # Adhkar Categories Grid (Light & Dark)
                (f"{BASE_URL}/?view=adhkar&theme=light", OUT_DIR / "adhkar-categories-light.png", 1040, 1280),
                (f"{BASE_URL}/?view=adhkar&theme=dark", OUT_DIR / "adhkar-categories-dark.png", 1040, 1280),
                # Calm Single-Dhikr Reading & Counting Screen (33-repeat progress ring)
                (f"{BASE_URL}/?view=adhkar&adhkar_cat=sleep&theme=light", OUT_DIR / "adhkar-reader-light.png", 980, 960),
                (f"{BASE_URL}/?view=adhkar&adhkar_cat=sleep&theme=dark", OUT_DIR / "adhkar-reader-dark.png", 980, 960),
                # Completion State («أكملت أذكار الصباح ✓»)
                (f"{BASE_URL}/?view=adhkar&adhkar_cat=morning&theme=light", OUT_DIR / "adhkar-complete-light.png", 980, 860),
                (f"{BASE_URL}/?view=adhkar&adhkar_cat=morning&theme=dark", OUT_DIR / "adhkar-complete-dark.png", 980, 860),
                # Updated Home Screen with Daily Wird & Streak
                (f"{BASE_URL}/?view=home&theme=light", OUT_DIR / "home-light.png", 1000, 1220),
                (f"{BASE_URL}/?view=home&theme=dark", OUT_DIR / "home-dark.png", 1000, 1220),
                # Updated Settings Screen with Local Reminder Option
                (f"{BASE_URL}/?view=settings&theme=light", OUT_DIR / "settings-light.png", 980, 1180),
                (f"{BASE_URL}/?view=settings&theme=dark", OUT_DIR / "settings-dark.png", 980, 1180),
            ]
            for url, out_path, w, h in shots:
                capture_firefox(url, out_path, prof_dir, width=w, height=h)
                print(f"Captured {out_path.name} ({out_path.stat().st_size:,} bytes)")

        # Fresh empty profile verify: first open must stay Light default
        with tempfile.TemporaryDirectory(prefix="ff_fresh_", dir=str(prof_base)) as fresh_prof:
            fprof = make_firefox_profile(Path(fresh_prof))
            capture_firefox(f"{BASE_URL}/", OUT_DIR / "fresh-default-home.png", fprof, width=1000, height=1220)
            print(f"Captured fresh-default-home.png ({(OUT_DIR / 'fresh-default-home.png').stat().st_size:,} bytes)")

        return 0
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        db_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
