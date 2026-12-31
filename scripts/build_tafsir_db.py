"""Build-time fetcher for QuranEnc tafsir & English meaning SQLite database.

Fetches (with written permission from Abdullah Radman, IslamHouse):
- Arabic Tafsir: التفسير اليسير v1.0.22
  https://quranenc.com/api/v1/translation/sura/arabic_yaseer/{1..114}
- English Meaning: Rowwad Translation Center v1.0.22
  https://quranenc.com/en/home/d/sqlite/english_rwwad

NEVER commit the generated SQLite file to the public repository.
"""

from __future__ import annotations

import concurrent.futures
import gzip
import io
import json
import os
import shutil
import sqlite3
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ARABIC_KEY = "arabic_yaseer"
ARABIC_NAME = "التفسير اليسير"
ARABIC_VERSION = "v1.0.22"

ENGLISH_KEY = "english_rwwad"
ENGLISH_NAME = "Rowwad Translation Center"
ENGLISH_VERSION = "v1.0.22"

SOURCE_ATTRIBUTION = "المصدر: QuranEnc.com"

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "build" / "tafsir_quranenc.sqlite"


def _fetch_bytes(url: str, timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Tasmee3-Build/1.5.8 (+https://github.com/mobadawyx4/tasmee3-quran)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _fetch_arabic_sura(sura: int) -> list[tuple[int, int, str, str]]:
    url = f"https://quranenc.com/api/v1/translation/sura/{ARABIC_KEY}/{sura}"
    data = json.loads(_fetch_bytes(url).decode("utf-8"))
    rows: list[tuple[int, int, str, str]] = []
    for item in data.get("result", []):
        s = int(item["sura"])
        a = int(item["aya"])
        # Preserve text & footnotes EXACTLY unchanged
        translation = item.get("translation") or ""
        footnotes = item.get("footnotes") or ""
        rows.append((s, a, translation, footnotes))
    return rows


def _fetch_english_sqlite() -> list[tuple[int, int, str, str]]:
    url = f"https://quranenc.com/en/home/d/sqlite/{ENGLISH_KEY}"
    raw = _fetch_bytes(url, timeout=60.0)
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        db_path: Path | None = None
        if raw[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                for name in zf.namelist():
                    if name.endswith((".db", ".sqlite", ".sqlite3")):
                        zf.extract(name, td_path)
                        db_path = td_path / name
                        break
        else:
            db_path = td_path / "english_rwwad.sqlite"
            db_path.write_bytes(raw)
        if db_path is None or not db_path.exists():
            raise RuntimeError("Could not locate SQLite file inside QuranEnc English download.")
        conn = sqlite3.connect(str(db_path))
        try:
            cur = conn.cursor()
            tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            target_table = None
            for t in tables:
                cols = {r[1].lower() for r in cur.execute(f"PRAGMA table_info({t})").fetchall()}
                if {"sura", "aya", "translation"}.issubset(cols):
                    target_table = t
                    has_fn = "footnotes" in cols
                    break
            if not target_table:
                raise RuntimeError(f"No sura/aya/translation table found in {tables}")
            if has_fn:
                q = f"SELECT sura, aya, translation, footnotes FROM {target_table}"
            else:
                q = f"SELECT sura, aya, translation, '' FROM {target_table}"
            rows = [
                (int(s), int(a), str(tr or ""), str(fn or ""))
                for s, a, tr, fn in cur.execute(q).fetchall()
            ]
            return rows
        finally:
            conn.close()


def build_db(out_path: Path = DEFAULT_OUT) -> tuple[Path, Path]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    print(f"[tafsir] Fetching {ARABIC_NAME} ({ARABIC_VERSION}) for surahs 1..114...")
    ar_rows: list[tuple[int, int, str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for batch in ex.map(_fetch_arabic_sura, range(1, 115)):
            ar_rows.extend(batch)
    ar_rows.sort()
    print(f"[tafsir] Arabic rows fetched: {len(ar_rows)}")

    print(f"[tafsir] Fetching {ENGLISH_NAME} ({ENGLISH_VERSION}) SQLite...")
    en_rows = _fetch_english_sqlite()
    en_rows.sort()
    print(f"[tafsir] English rows fetched: {len(en_rows)}")

    conn = sqlite3.connect(str(out_path))
    try:
        conn.executescript(
            """
            CREATE TABLE meta (
                key TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                version TEXT NOT NULL,
                source TEXT NOT NULL
            );
            CREATE TABLE tafsir (
                source_key TEXT NOT NULL,
                sura INTEGER NOT NULL,
                aya INTEGER NOT NULL,
                translation TEXT NOT NULL,
                footnotes TEXT NOT NULL,
                PRIMARY KEY (source_key, sura, aya)
            );
            """
        )
        conn.executemany(
            "INSERT INTO meta (key, name, version, source) VALUES (?, ?, ?, ?)",
            [
                (ARABIC_KEY, ARABIC_NAME, ARABIC_VERSION, SOURCE_ATTRIBUTION),
                (ENGLISH_KEY, ENGLISH_NAME, ENGLISH_VERSION, SOURCE_ATTRIBUTION),
            ],
        )
        conn.executemany(
            "INSERT OR REPLACE INTO tafsir (source_key, sura, aya, translation, footnotes) VALUES (?, ?, ?, ?, ?)",
            [(ARABIC_KEY, s, a, tr, fn) for s, a, tr, fn in ar_rows],
        )
        conn.executemany(
            "INSERT OR REPLACE INTO tafsir (source_key, sura, aya, translation, footnotes) VALUES (?, ?, ?, ?, ?)",
            [(ENGLISH_KEY, s, a, tr, fn) for s, a, tr, fn in en_rows],
        )
        conn.commit()
        conn.execute("VACUUM")
    finally:
        conn.close()

    gz_path = out_path.with_suffix(".sqlite.gz")
    with open(out_path, "rb") as f_in, gzip.open(gz_path, "wb", compresslevel=9) as f_out:
        shutil.copyfileobj(f_in, f_out)

    raw_mb = out_path.stat().st_size / (1024 * 1024)
    gz_mb = gz_path.stat().st_size / (1024 * 1024)
    print(f"[tafsir] Built {out_path} ({raw_mb:.2f} MB) and {gz_path} ({gz_mb:.2f} MB)")
    return out_path, gz_path


if __name__ == "__main__":
    build_db()
