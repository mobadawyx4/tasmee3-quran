#!/usr/bin/env python3
"""Download GGML model (verified SHA-256) and 3 EveryAyah sample clips for Gate 1 proof."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tasmee3.model_manager import ModelManager


GATE1_CLIPS = [
    ("Husary_128kbps", ["001001", "001002", "001003", "001004"]),
    ("Alafasy_128kbps", ["112001", "112002", "112003", "112004"]),
    ("Husary_128kbps", ["108001", "108002", "108003"]),
]


def main() -> int:
    print("Downloading & verifying GGML model...")
    manager = ModelManager()
    last_pct = [-1]

    def _cb(done: int, total: int) -> None:
        pct = int((done / total) * 100) if total else 0
        if pct >= last_pct[0] + 10:
            last_pct[0] = pct
            print(f"  Model: {pct}% ({done / 1_048_576:.1f}/{total / 1_048_576:.1f} MiB)", flush=True)

    path = manager.ensure_model(progress_callback=_cb)
    print(f"Model verified: {path}")

    out_dir = PROJECT_ROOT / "tmp_eval" / "gate1" / "mp3"
    out_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=30.0) as client:
        for reciter, ids in GATE1_CLIPS:
            for ayah_id in ids:
                dest = out_dir / f"{reciter}_{ayah_id}.mp3"
                if dest.exists() and dest.stat().st_size > 1000:
                    continue
                url = f"https://everyayah.com/data/{reciter}/{ayah_id}.mp3"
                resp = client.get(url)
                resp.raise_for_status()
                dest.write_bytes(resp.content)
                print(f"  Fetched {dest.name} ({len(resp.content)} bytes)")
    print("All Gate 1 downloads complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
