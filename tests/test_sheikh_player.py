"""Tests for 'Listen to the Sheikh' reciter catalog, LRU cache, and settings."""

from __future__ import annotations

import os
from pathlib import Path

from tasmee3.reciter import (
    DEFAULT_RECITER,
    enforce_recitation_cache_lru,
    everyayah_url,
    resolve_reciter,
)
from tasmee3.storage import LocalStorage


def test_reciter_catalog_and_everyayah_urls():
    assert resolve_reciter(None)["id"] == DEFAULT_RECITER
    assert resolve_reciter("alafasy")["folder"] == "Alafasy_128kbps"
    assert resolve_reciter("husary")["folder"] == "Husary_128kbps"
    assert everyayah_url("alafasy", 1, 1) == "https://everyayah.com/data/Alafasy_128kbps/001001.mp3"
    assert everyayah_url("husary", 2, 255) == "https://everyayah.com/data/Husary_128kbps/002255.mp3"


def test_recitation_cache_lru_evicts_oldest_first(tmp_path: Path):
    folder = tmp_path / "Alafasy_128kbps"
    folder.mkdir(parents=True)
    f1 = folder / "001001.mp3"
    f2 = folder / "001002.mp3"
    f3 = folder / "001003.mp3"
    f1.write_bytes(b"a" * 1000)
    f2.write_bytes(b"b" * 1000)
    f3.write_bytes(b"c" * 1000)
    os.utime(f1, (100, 100))
    os.utime(f2, (200, 200))
    os.utime(f3, (300, 300))

    evicted = enforce_recitation_cache_lru(tmp_path, max_bytes=2100)
    assert evicted == 1
    assert not f1.exists()
    assert f2.exists() and f3.exists()


def test_storage_persists_reciter_setting(tmp_path: Path):
    store = LocalStorage(db_path=tmp_path / "test.db")
    assert store.get_settings()["reciter"] == "alafasy"
    updated = store.update_settings({"reciter": "husary"})
    assert updated["reciter"] == "husary"


def test_reciters_catalog_has_all_verified_sheikhs():
    from tasmee3.reciter import RECITERS, list_reciters

    items = list_reciters()
    assert len(items) >= 16
    ids = {r["id"] for r in items}
    for required in ("alafasy", "husary", "minshawy", "abdulbasit", "ghamdi", "shuraim", "muaiqly", "juhani"):
        assert required in ids
        assert required in RECITERS


def test_mushaf_redesign_markup_and_styles():
    root = Path(__file__).resolve().parents[1]
    html = (root / "tasmee3" / "static" / "index.html").read_text(encoding="utf-8")
    css = (root / "tasmee3" / "static" / "styles.css").read_text(encoding="utf-8")
    js = (root / "tasmee3" / "static" / "app.js").read_text(encoding="utf-8")

    for token in (
        'id="btn-quran-bookmark"',
        'id="btn-quran-menu"',
        'class="mushaf-corner mushaf-corner-tr"',
        'id="quran-page-cartouche-num"',
        'id="sheikh-waveform"',
        'class="quran-bottom-nav"',
        "الرئيسية",
        "المصحف",
        "بحث",
        "المحفوظة",
        "الإعدادات",
    ):
        assert token in html, f"Missing {token} in index.html"

    for token in (
        ".mushaf-corner",
        ".quran-page-cartouche",
        ".quran-bismillah-divider",
        ".quran-bottom-nav",
        ".sheikh-waveform",
    ):
        assert token in css, f"Missing {token} in styles.css"

    for token in (
        "quran-page-cartouche-num",
        "surah-floral",
        "btn-qnav-home",
        "sheikh-waveform",
    ):
        assert token in js, f"Missing {token} in app.js"


def test_all_16_reciters_have_distinct_urls_and_mobile_bootstrap_mapping():
    from tasmee3.reciter import RECITERS

    assert len(RECITERS) == 16
    urls = [everyayah_url(rid, 1, 1) for rid in RECITERS]
    assert len(set(urls)) == 16, "Every reciter must map to a distinct EveryAyah URL"

    root = Path(__file__).resolve().parents[1]
    bootstrap = (root / "mobile" / "src" / "www" / "bootstrap.js").read_text(encoding="utf-8")
    assert "HUSARY_BASE_URL" not in bootstrap, "Hardcoded HUSARY_BASE_URL must be removed"
    assert "${rec.id}:${surah}:${ayah}" in bootstrap, "Mobile audio cache key must include reciter"
    for rid, info in RECITERS.items():
        assert f'{rid}: "{info["folder"]}"' in bootstrap, f"Missing {rid} folder in mobile bootstrap"


def test_api_listen_serves_distinct_reciters_and_separate_cache(tmp_path: Path, monkeypatch):
    import hashlib
    import httpx
    from fastapi.testclient import TestClient
    from tasmee3.api.app import create_app

    cache_dir = tmp_path / "recitations" / "Husary_128kbps"
    cache_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("tasmee3.api.app.get_recitation_cache_dir", lambda: cache_dir)

    seen_urls: list[str] = []

    class _FakeResp:
        def __init__(self, url: str):
            self.content = (f"MP3-DATA-FOR-{url}-" + ("x" * 1024)).encode("utf-8")

        def raise_for_status(self):
            return None

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str):
            seen_urls.append(url)
            return _FakeResp(url)

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    storage = LocalStorage(db_path=tmp_path / "h.db")
    app = create_app(storage=storage)
    client = TestClient(app)

    hashes: dict[str, str] = {}
    for rid in ("alafasy", "husary", "minshawy", "abdulbasit"):
        res = client.get(f"/api/listen?surah=1&ayah=1&reciter={rid}")
        assert res.status_code == 200
        assert res.headers.get("x-tasmee3-reciter") == rid
        hashes[rid] = hashlib.sha256(res.content).hexdigest()

    assert len(set(hashes.values())) == 4, "Each reciter must return distinct audio bytes"
    assert len(set(seen_urls)) == 4, "Each reciter must fetch its own EveryAyah URL"
