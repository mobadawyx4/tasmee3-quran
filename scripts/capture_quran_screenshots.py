#!/usr/bin/env python3
"""Capture light & dark desktop & mobile screenshots for the Quran reader, home card & settings."""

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
from tasmee3.quran_text import load_quran_corpus
from tasmee3.storage import LocalStorage

OUT_DIR = PROJECT_ROOT / "docs" / "screenshots"
PORT = 8780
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


def optimize_png(path: Path, colors: int = 128) -> None:
    """Shrink flat-UI screenshots to a compact palette PNG when Pillow is available."""
    try:
        from PIL import Image
    except ImportError:
        return
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        quantized = rgb.quantize(
            colors=colors,
            method=Image.Quantize.MEDIANCUT,
            dither=Image.Dither.NONE,
        )
        quantized.save(path, format="PNG", optimize=True)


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
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=45, check=False)
            min_bytes = 100 if url == "about:blank" else 1000
            if proc.returncode == 0 and out_png.exists() and out_png.stat().st_size >= min_bytes:
                return
            last_err = f"rc={proc.returncode}, stderr={proc.stderr[:300]}"
        except subprocess.TimeoutExpired:
            last_err = "timeout after 45s"
            time.sleep(0.5)
    raise RuntimeError(f"Firefox screenshot failed for {url}: {last_err}")


def full_counts(cat_id: str) -> dict[str, int]:
    cat = get_adhkar_corpus().get_category(cat_id)
    return {str(it.index): it.count for it in cat.items}


def main() -> int:
    prof_base = PROJECT_ROOT / "tmp_eval"
    prof_base.mkdir(parents=True, exist_ok=True)
    db_path = prof_base / "quran_shots.db"
    db_path.unlink(missing_ok=True)

    db = LocalStorage(db_path)
    today = date.today()
    today_str = today.isoformat()

    # Seed 4 previous consecutive Quran wird days (pages 2..21) => 4-day streak,
    # then read page 1 today -> 1/5 today, 21 pages of khatmah, bookmark on page 50 (3:1).
    quran = load_quran_corpus()
    for back, pages in (
        (4, range(2, 7)),
        (3, range(7, 12)),
        (2, range(12, 17)),
        (1, range(17, 22)),
    ):
        d = (today - timedelta(days=back)).isoformat()
        for p in pages:
            db.mark_quran_page_read(p, d)
    db.mark_quran_page_read(1, today_str)
    bm_page = 50
    bm_surah, bm_ayah = quran.get_page_range(bm_page)[0]
    db.set_quran_bookmark(bm_page, bm_surah, bm_ayah)

    # Seed adhkar progress so the updated home screenshot shows both cards alive.
    morning_all = full_counts("morning")
    evening_all = full_counts("evening")
    for back in (4, 3, 2, 1):
        d = (today - timedelta(days=back)).isoformat()
        db.save_adhkar_progress(day_date=d, category_id="morning", current_index=23, counts=morning_all, completed=True)
        db.save_adhkar_progress(day_date=d, category_id="evening", current_index=21, counts=evening_all, completed=True)
    db.save_adhkar_progress(day_date=today_str, category_id="morning", current_index=23, counts=morning_all, completed=True)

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

        with tempfile.TemporaryDirectory(prefix="ff_quran_", dir=str(prof_base)) as shared_prof:
            prof_dir = make_firefox_profile(Path(shared_prof))
            probe = prof_base / "ff_probe_quran.png"
            capture_firefox("about:blank", probe, prof_dir, width=320, height=240)
            probe.unlink(missing_ok=True)

            shots = [
                # Mushaf reading view — desktop (Light & Dark)
                (f"{BASE_URL}/?view=quran&page={bm_page}&theme=light", OUT_DIR / "quran-wird-light.png", 1240, 900),
                (f"{BASE_URL}/?view=quran&page={bm_page}&theme=dark", OUT_DIR / "quran-wird-dark.png", 1240, 900),
                # Mushaf reading view — mobile (Light & Dark)
                (f"{BASE_URL}/?view=quran&page={bm_page}&theme=light", OUT_DIR / "quran-wird-mobile-light.png", 390, 844),
                (f"{BASE_URL}/?view=quran&page={bm_page}&theme=dark", OUT_DIR / "quran-wird-mobile-dark.png", 390, 844),
                # Updated Home Screen with both Daily Wird cards
                (f"{BASE_URL}/?view=home&theme=light", OUT_DIR / "home-light.png", 1000, 1320),
                (f"{BASE_URL}/?view=home&theme=dark", OUT_DIR / "home-dark.png", 1000, 1320),
                # Updated Settings Screen with Quran goal & reminder controls
                (f"{BASE_URL}/?view=settings&theme=light", OUT_DIR / "settings-light.png", 980, 1460),
                (f"{BASE_URL}/?view=settings&theme=dark", OUT_DIR / "settings-dark.png", 980, 1460),
            ]
            for url, out_path, w, h in shots:
                capture_firefox(url, out_path, prof_dir, width=w, height=h)
                optimize_png(out_path)
                print(f"Captured {out_path.name} ({out_path.stat().st_size:,} bytes)")

        return 0
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        db_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
