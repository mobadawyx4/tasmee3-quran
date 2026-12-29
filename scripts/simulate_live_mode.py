#!/usr/bin/env python3
"""Simulate a real audio-chunked Live Recitation Mode session end-to-end.

Feeds real EveryAyah audio chunks through the live API with:
- Green progressive reveal (unreached words stay hidden)
- Deliberate skipped words (Ayah 3 skipped -> red underline + single alert)
- Deliberate wrong/substituted word (red underline + single alert, held pointer,
  no second alert on repeat mistake)
- Optional mid-recitation screenshots via headless Firefox
- Skip button («تخطي») advancing pointer
- Final report matching live state 1-to-1
- Exact per-chunk latency measurements
"""

from __future__ import annotations

import argparse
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
OUT_DIR = PROJECT_ROOT / "docs" / "screenshots"
PORT = 8771
BASE_URL = f"http://127.0.0.1:{PORT}"


def capture_firefox(url: str, out_png: Path, width: int = 1000, height: int = 1320) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    prof_base = PROJECT_ROOT / "tmp_eval"
    prof_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ff_live_", dir=str(prof_base)) as profile_dir:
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
            raise RuntimeError(f"Firefox screenshot failed: rc={proc.returncode}, stderr={proc.stderr[:300]}")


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
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", action="store_true", help="Capture mid-recitation screenshots via Firefox")
    args = parser.parse_args()

    db_path = PROJECT_ROOT / "tmp_eval" / "live_sim.db"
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

        # Start Live Mode on Al-Fatiha 1:1-7 (29 words) in STRICT mode to verify pointer-hold & skip button
        r_start = httpx.post(
            f"{BASE_URL}/api/live/start",
            json={"surah": 1, "start_ayah": 1, "end_ayah": 7, "mode": "strict"},
            timeout=10.0,
        )
        r_start.raise_for_status()
        lid = r_start.json()["live_session_id"]
        print(f"Started live session {lid} for Al-Fatiha 1:1-7 (29 words)")

        latencies: list[tuple[str, float, float]] = []

        # Chunk 1: Ayah 1 (correct -> 4 green words revealed)
        c1 = send_chunk(lid, MP3_DIR / "Husary_128kbps_001001.mp3")
        s1 = c1["state"]
        latencies.append(("Chunk 1 (1:1 correct)", c1["chunk_duration_seconds"], s1["latency_ms"]))
        assert s1["pointer"] == 4, s1
        assert s1["should_alert"] is False
        assert all(w["status"] == "correct" and w["revealed"] for w in s1["words"][:4])
        assert all(not w["revealed"] for w in s1["words"][4:])
        print(f"  [OK] Chunk 1: pointer={s1['pointer']}/29, alert={s1['should_alert']}, latency={s1['latency_ms']:.0f}ms")

        # Chunk 2: Ayah 2 (correct -> 8 green words revealed)
        c2 = send_chunk(lid, MP3_DIR / "Husary_128kbps_001002.mp3")
        s2 = c2["state"]
        latencies.append(("Chunk 2 (1:2 correct)", c2["chunk_duration_seconds"], s2["latency_ms"]))
        assert s2["pointer"] == 8, s2
        assert s2["should_alert"] is False
        print(f"  [OK] Chunk 2: pointer={s2['pointer']}/29, alert={s2['should_alert']}, latency={s2['latency_ms']:.0f}ms")

        # Chunk 3: Deliberately SKIP Ayah 3 (الرَّحْمَنِ الرَّحِيمِ), jump straight to Ayah 4 (مَالِكِ يَوْمِ الدِّينِ)!
        c3 = send_chunk(lid, MP3_DIR / "Husary_128kbps_001004.mp3")
        s3 = c3["state"]
        latencies.append(("Chunk 3 (1:4 after skipping 1:3)", c3["chunk_duration_seconds"], s3["latency_ms"]))
        assert s3["should_alert"] is True and s3["alert_reason"] == "missing", s3
        assert s3["words"][8]["status"] == "missing" and s3["words"][8]["red_underline"] is True
        assert s3["words"][9]["status"] == "missing" and s3["words"][9]["red_underline"] is True
        assert s3["words"][10]["status"] == "correct"
        assert s3["words"][11]["status"] == "correct"
        assert s3["words"][12]["status"] == "correct"
        assert s3["pointer"] == 13
        print(f"  [OK] Chunk 3 (skipped 1:3): pointer={s3['pointer']}/29, alert={s3['should_alert']} ({s3['alert_reason']}), latency={s3['latency_ms']:.0f}ms")

        # Chunk 4: Deliberately say a WRONG word at pointer 13 (feed 112:2 اللَّهُ الصَّمَدُ instead of إِيَّاكَ)
        c4 = send_chunk(lid, MP3_DIR / "Alafasy_128kbps_112002.mp3")
        s4 = c4["state"]
        latencies.append(("Chunk 4 (wrong words at 1:5)", c4["chunk_duration_seconds"], s4["latency_ms"]))
        assert s4["pointer"] == 13, "Pointer MUST stay held on wrong word!"
        assert s4["should_alert"] is True and s4["alert_reason"] == "substituted", s4
        assert s4["words"][13]["status"] == "error" and s4["words"][13]["red_underline"] is True
        assert s4["words"][14]["revealed"] is False, "Remaining words must stay hidden!"
        print(f"  [OK] Chunk 4 (wrong word): pointer HELD at {s4['pointer']}/29, alert={s4['should_alert']} ({s4['alert_reason']}), latency={s4['latency_ms']:.0f}ms")

        # Chunk 5: Repeat wrong word on SAME pointer -> MUST NOT alert a second time!
        c5 = send_chunk(lid, MP3_DIR / "Alafasy_128kbps_112002.mp3")
        s5 = c5["state"]
        latencies.append(("Chunk 5 (repeat wrong word)", c5["chunk_duration_seconds"], s5["latency_ms"]))
        assert s5["pointer"] == 13
        assert s5["should_alert"] is False, "Must NEVER play alert twice for same wrong word!"
        print(f"  [OK] Chunk 5 (repeat wrong): pointer HELD at {s5['pointer']}/29, alert={s5['should_alert']} (no duplicate beep!), latency={s5['latency_ms']:.0f}ms")

        # Capture mid-recitation live-mode screenshots right here!
        if args.screenshots:
            for theme, fname in [("dark", "live-mode-dark.png"), ("light", "live-mode-light.png")]:
                url = f"{BASE_URL}/?theme={theme}&live_session={lid}"
                out = OUT_DIR / fname
                print(f"  Capturing {fname} from {url} ...")
                capture_firefox(url, out, width=1000, height=1360)
                print(f"  Saved {out} ({out.stat().st_size} bytes)")

        # Press «تخطي» skip button -> advances pointer from 13 to 14, preserving red error on 13
        r_skip = httpx.post(f"{BASE_URL}/api/live/{lid}/skip", timeout=10.0)
        r_skip.raise_for_status()
        s_skip = r_skip.json()["state"]
        assert s_skip["pointer"] == 14
        assert s_skip["words"][13]["status"] == "error" and s_skip["words"][13]["skipped_by_user"] is True
        print(f"  [OK] Skip button («تخطي»): pointer advanced to {s_skip['pointer']}/29")

        # Continue reciting Ayah 5 (إِيَّاكَ نَعْبُدُ وَإِيَّاكَ نَسْتَعِينُ), Ayah 6, Ayah 7
        for ayah_idx in (5, 6, 7):
            cx = send_chunk(lid, MP3_DIR / f"Husary_128kbps_00100{ayah_idx}.mp3")
            sx = cx["state"]
            latencies.append((f"Chunk (1:{ayah_idx})", cx["chunk_duration_seconds"], sx["latency_ms"]))
            print(f"  [OK] Chunk 1:{ayah_idx}: pointer={sx['pointer']}/29, completed={sx['completed']}, alert={sx['should_alert']}, latency={sx['latency_ms']:.0f}ms")

        # Finish live session and verify final report matches live results
        r_fin = httpx.post(f"{BASE_URL}/api/live/{lid}/finish", timeout=60.0)
        r_fin.raise_for_status()
        fin = r_fin.json()
        rep = fin["report"]
        assert rep["counts"]["missing"] == 2, rep["counts"]
        assert rep["counts"]["substituted"] == 1, rep["counts"]
        assert rep["counts"]["correct"] == 26, rep["counts"]
        print("\n=== LIVE SIMULATION FINAL REPORT ===")
        print(f"  Score: {rep['score']} / 100")
        print(f"  Counts: {rep['counts']}")
        print(f"  Audio deleted: {fin['audio_deleted']}")

        ms_vals = [x[2] for x in latencies]
        dur_vals = [x[1] for x in latencies]
        print("\n=== MEASURED CHUNK LATENCY (CPU, offline whisper.cpp q8_0) ===")
        for lbl, dur, ms in latencies:
            rtf = (ms / 1000.0) / dur if dur > 0 else 0.0
            print(f"  {lbl:<36} audio={dur:4.2f}s  latency={ms:6.1f} ms  RTF={rtf:.2f}x")
        print(
            f"  Summary: min={min(ms_vals):.1f} ms, mean={sum(ms_vals)/len(ms_vals):.1f} ms, "
            f"max={max(ms_vals):.1f} ms (mean audio chunk={sum(dur_vals)/len(dur_vals):.2f}s)"
        )
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        db_path.unlink(missing_ok=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
