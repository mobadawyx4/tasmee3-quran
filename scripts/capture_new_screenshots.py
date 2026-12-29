#!/usr/bin/env python3
"""End-to-end verification and screenshot capture for Live Mode + Hint, Mistakes page, and Similar-Verse Slip."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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

MP3_DIR = PROJECT_ROOT / "tmp_eval" / "eval_mp3"
WAV_DIR = PROJECT_ROOT / "tmp_eval" / "eval_wav"
OUT_DIR = PROJECT_ROOT / "docs" / "screenshots"
PORT = 8773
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


def capture_firefox(url: str, out_png: Path, prof_dir: Path, width: int = 1000, height: int = 1380) -> None:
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
    for attempt in range(2):
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=40, check=False)
            min_bytes = 100 if url == "about:blank" else 1000
            if proc.returncode == 0 and out_png.exists() and out_png.stat().st_size >= min_bytes:
                return
            last_err = f"rc={proc.returncode}, stderr={proc.stderr[:300]}"
        except subprocess.TimeoutExpired:
            last_err = "timeout after 25s"
            time.sleep(0.5)
    raise RuntimeError(f"Firefox screenshot failed for {url}: {last_err}")


def send_chunk(lid: str, mp3_path: Path) -> dict:
    with mp3_path.open("rb") as f:
        r = httpx.post(
            f"{BASE_URL}/api/live/{lid}/chunk",
            files={"audio": (mp3_path.name, f.read(), "audio/mpeg")},
            timeout=60.0,
        )
    r.raise_for_status()
    return r.json()


def main() -> int:
    prof_base = PROJECT_ROOT / "tmp_eval"
    prof_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ff_shared_", dir=str(prof_base)) as shared_prof:
        prof_dir = make_firefox_profile(Path(shared_prof))
        probe = PROJECT_ROOT / "tmp_eval" / "ff_probe.png"
        capture_firefox("about:blank", probe, prof_dir, width=320, height=240)
        probe.unlink(missing_ok=True)

        db_path = PROJECT_ROOT / "tmp_eval" / "feat_shots.db"
        db_path.unlink(missing_ok=True)

        app = create_app(storage=LocalStorage(db_path))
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

            m0 = WAV_DIR / "mistake_0.wav"
            for _ in range(2):
                r = httpx.post(
                    f"{BASE_URL}/api/check",
                    files={"audio": (m0.name, m0.read_bytes(), "audio/wav")},
                    data={"surah": "1", "start_ayah": "1", "end_ayah": "4"},
                    timeout=60.0,
                )
                r.raise_for_status()

            baq = WAV_DIR / "Husary_128kbps_s002_1_5.wav"
            r_baq = httpx.post(
                f"{BASE_URL}/api/check",
                files={"audio": (baq.name, baq.read_bytes(), "audio/wav")},
                data={"surah": "2", "start_ayah": "1", "end_ayah": "5"},
                timeout=120.0,
            )
            r_baq.raise_for_status()

            nas_1_3 = PROJECT_ROOT / "tmp_eval" / "eval_wav" / "nas_1_3_for_slip.wav"
            if not nas_1_3.exists():
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loglevel", "error",
                        "-i", str(MP3_DIR / "Alafasy_128kbps_114001.mp3"),
                        "-i", str(MP3_DIR / "Alafasy_128kbps_114002.mp3"),
                        "-i", str(MP3_DIR / "Alafasy_128kbps_114003.mp3"),
                        "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1[out]",
                        "-map", "[out]", "-ar", "16000", "-ac", "1", str(nas_1_3),
                    ],
                    check=True,
                )
            r_slip = httpx.post(
                f"{BASE_URL}/api/check",
                files={"audio": (nas_1_3.name, nas_1_3.read_bytes(), "audio/wav")},
                data={"surah": "113", "start_ayah": "1", "end_ayah": "3"},
                timeout=60.0,
            )
            r_slip.raise_for_status()
            slip_payload = r_slip.json()
            slip_sid = slip_payload["session_id"]
            assert slip_payload["report"]["similar_verse_slip"] is not None
            print("Similar-verse slip verified:", slip_payload["report"]["similar_verse_slip"]["notice_ar"])

            ls = httpx.post(
                f"{BASE_URL}/api/live/start",
                json={"surah": 1, "start_ayah": 1, "end_ayah": 7, "mode": "strict"},
                timeout=10.0,
            ).json()
            lid = ls["live_session_id"]
            send_chunk(lid, MP3_DIR / "Husary_128kbps_001001.mp3")
            send_chunk(lid, MP3_DIR / "Husary_128kbps_001002.mp3")
            send_chunk(lid, MP3_DIR / "Husary_128kbps_001004.mp3")
            send_chunk(lid, MP3_DIR / "Alafasy_128kbps_112002.mp3")
            httpx.post(f"{BASE_URL}/api/live/{lid}/skip", timeout=10.0).raise_for_status()
            h = httpx.post(f"{BASE_URL}/api/live/{lid}/hint", timeout=10.0).json()
            assert h["hinted_word"]["index"] == 14

            ls2 = httpx.post(
                f"{BASE_URL}/api/live/start",
                json={"surah": 1, "start_ayah": 1, "end_ayah": 7, "mode": "normal"},
                timeout=10.0,
            ).json()
            lid2 = ls2["live_session_id"]
            send_chunk(lid2, MP3_DIR / "Husary_128kbps_001001.mp3")
            send_chunk(lid2, MP3_DIR / "Husary_128kbps_001002.mp3")
            send_chunk(lid2, MP3_DIR / "Husary_128kbps_001004.mp3")

            baq_sid = r_baq.json()["session_id"]

            # 1. Verify FIRST-OPEN DEFAULT THEME (brand-new fresh Firefox profile, NO ?theme= param!)
            with tempfile.TemporaryDirectory(prefix="ff_fresh_default_", dir=str(prof_base)) as fresh_prof:
                fresh_dir = make_firefox_profile(Path(fresh_prof))
                fresh_out = OUT_DIR / "fresh-default-home.png"
                print("Capturing fresh-default-home.png (no ?theme= param, fresh profile) ...")
                capture_firefox(f"{BASE_URL}/", fresh_out, fresh_dir, width=1000, height=960)
                print(f"  Saved {fresh_out} ({fresh_out.stat().st_size} bytes)")

            targets = [
                # Home (Light & Dark)
                (f"{BASE_URL}/?view=home&theme=light", OUT_DIR / "home-light.png", 1000, 960),
                (f"{BASE_URL}/?view=home&theme=dark", OUT_DIR / "home-dark.png", 1000, 960),
                # Reading Page — Al-Baqarah 1-5 (Light & Dark)
                (f"{BASE_URL}/?view=reader&surah=2&start_ayah=1&end_ayah=5&theme=light&hidden=0", OUT_DIR / "mushaf-light.png", 1000, 920),
                (f"{BASE_URL}/?view=reader&surah=2&start_ayah=1&end_ayah=5&theme=dark&hidden=0", OUT_DIR / "mushaf-dark.png", 1000, 920),
                # Hidden Mode (Light & Dark)
                (f"{BASE_URL}/?view=reader&surah=1&start_ayah=1&end_ayah=7&theme=light&hidden=1", OUT_DIR / "mushaf-hidden-light.png", 1000, 880),
                (f"{BASE_URL}/?view=reader&surah=1&start_ayah=1&end_ayah=7&theme=dark&hidden=1", OUT_DIR / "mushaf-hidden-dark.png", 1000, 880),
                # Live Mode Mid-Recitation (Light & Dark) + Live Hint
                (f"{BASE_URL}/?theme=light&live_session={lid2}", OUT_DIR / "live-mode-light.png", 1000, 900),
                (f"{BASE_URL}/?theme=dark&live_session={lid2}", OUT_DIR / "live-mode-dark.png", 1000, 900),
                (f"{BASE_URL}/?theme=light&live_session={lid}", OUT_DIR / "live-hint-light.png", 1000, 900),
                # Results Screen (Light & Dark) — taller height so both action buttons are framed cleanly
                (f"{BASE_URL}/?theme=light&session={baq_sid}", OUT_DIR / "results-light.png", 1000, 1200),
                (f"{BASE_URL}/?theme=dark&session={baq_sid}", OUT_DIR / "results-dark.png", 1000, 1200),
                # Subpages + Similar-Verse Slip
                (f"{BASE_URL}/?view=mistakes&theme=light", OUT_DIR / "mistakes-light.png", 1000, 1180),
                (f"{BASE_URL}/?view=mistakes&theme=dark", OUT_DIR / "mistakes-dark.png", 1000, 1180),
                (f"{BASE_URL}/?view=history&theme=light", OUT_DIR / "history-light.png", 1000, 900),
                (f"{BASE_URL}/?view=history&theme=dark", OUT_DIR / "history-dark.png", 1000, 900),
                (f"{BASE_URL}/?view=settings&theme=light", OUT_DIR / "settings-light.png", 1000, 960),
                (f"{BASE_URL}/?view=settings&theme=dark", OUT_DIR / "settings-dark.png", 1000, 960),
                (f"{BASE_URL}/?theme=dark&session={slip_sid}", OUT_DIR / "similar-slip-dark.png", 1000, 1240),
            ]
            for url, out_png, w, h_px in targets:
                print(f"Capturing {out_png.name} ...")
                capture_firefox(url, out_png, prof_dir, width=w, height=h_px)
                print(f"  Saved {out_png} ({out_png.stat().st_size} bytes)")

        finally:
            server.should_exit = True
            thread.join(timeout=5)
            db_path.unlink(missing_ok=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
