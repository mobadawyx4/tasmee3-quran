#!/usr/bin/env python3
"""Download temporary EveryAyah clips into tmp_eval/ (gitignored) for Gate 4 evaluation."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# (reciter_dir, surah, start_ayah, end_ayah)
EVAL_PASSAGES = [
    ("Husary_128kbps", 1, 1, 7),
    ("Alafasy_128kbps", 1, 1, 7),
    ("Husary_128kbps", 2, 1, 5),
    ("Alafasy_128kbps", 2, 255, 255),
    ("Alafasy_128kbps", 93, 1, 11),
    ("Husary_128kbps", 103, 1, 3),
    ("Husary_128kbps", 108, 1, 3),
    ("Alafasy_128kbps", 109, 1, 6),
    ("Husary_128kbps", 110, 1, 3),
    ("Alafasy_128kbps", 112, 1, 4),
    ("Husary_128kbps", 113, 1, 5),
    ("Alafasy_128kbps", 114, 1, 6),
]


def main() -> int:
    mp3_dir = PROJECT_ROOT / "tmp_eval" / "eval_mp3"
    mp3_dir.mkdir(parents=True, exist_ok=True)

    needed: list[tuple[str, str]] = []
    seen = set()
    for reciter, surah, start_a, end_a in EVAL_PASSAGES:
        for a in range(start_a, end_a + 1):
            key = (reciter, f"{surah:03d}{a:03d}")
            if key not in seen:
                seen.add(key)
                needed.append(key)

    fetched = 0
    with httpx.Client(follow_redirects=True, timeout=30.0) as client:
        for reciter, ayah_id in needed:
            dest = mp3_dir / f"{reciter}_{ayah_id}.mp3"
            if dest.exists() and dest.stat().st_size > 1000:
                continue
            url = f"https://everyayah.com/data/{reciter}/{ayah_id}.mp3"
            resp = client.get(url)
            resp.raise_for_status()
            dest.write_bytes(resp.content)
            fetched += 1
            if fetched % 10 == 0:
                print(f"  Downloaded {fetched} clips...", flush=True)

    print(f"Evaluation MP3 cache ready: {len(needed)} total clips ({fetched} newly fetched).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
