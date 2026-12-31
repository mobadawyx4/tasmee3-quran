"""Regression tests for ayah actions, saved notes/favorites, and hidden tafsir UI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.storage import LocalStorage
from tasmee3.tafsir import TAFSIR_UI_ENABLED

ROOT = Path(__file__).resolve().parent.parent


def test_tafsir_ui_hidden_and_not_bundled_in_mobile():
    html = (ROOT / "tasmee3" / "static" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "tasmee3" / "static" / "app.js").read_text(encoding="utf-8")
    build_web = (ROOT / "mobile" / "scripts" / "build-web.mjs").read_text(encoding="utf-8")

    assert TAFSIR_UI_ENABLED is False
    for gone in (
        "quran-tafsir-sheet",
        "btn-ayah-open-library",
        "tafsir-body-text",
        ">المكتبة<",
    ):
        assert gone not in html, f"Tafsir UI still present in index.html: {gone}"
    assert "/api/tafsir" not in js
    assert "openTafsirSheet" not in js
    assert "tafsirEls" not in js

    # Mobile bundle must not copy the QuranEnc tafsir database into app.zip.
    assert "copyFileSync(tafsir" not in build_web
    assert 'startsWith("tafsir_quranenc")' in build_web

    # Ayah tap sheet keeps the required actions (bookmark, recitation, play from
    # here, repeat, tasmee this ayah, notes, favorites, share).
    for token in (
        'id="btn-ayah-bookmark"',
        'id="btn-ayah-listen"',
        'id="btn-ayah-play-from"',
        'id="btn-ayah-repeat"',
        'id="btn-ayah-tasmee"',
        'id="btn-ayah-note"',
        'id="btn-ayah-favorite"',
        'id="btn-ayah-share"',
        'id="quran-note-sheet"',
        'id="quran-saved-sheet"',
    ):
        assert token in html, f"Missing ayah action markup: {token}"

    # Saved button must open the favorites/notes sheet, not the wird sheet.
    assert "openQuranSavedSheet()" in js

    # «سجلي» must be a valid routed view (previously clicking it bounced home)
    # and Quran nav sheets must be opened with real element helpers.
    assert '"log"' in js and 'showView("log")' in js
    assert 'openQuranSheet("jump")' not in js
    assert 'openQuranSheet("wird")' not in js


def test_quran_saved_favorites_and_notes_roundtrip(tmp_path: Path):
    db = LocalStorage(tmp_path / "saved.db")
    app = create_app(storage=db)
    client = TestClient(app)

    empty = client.get("/api/quran/saved")
    assert empty.status_code == 200
    assert empty.json() == {"favorites": [], "notes": []}

    fav = client.post("/api/quran/favorite", json={"surah": 1, "ayah": 1, "favorite": True})
    assert fav.status_code == 200
    body = fav.json()
    assert body["favorite"] is True
    assert len(body["favorites"]) == 1
    item = body["favorites"][0]
    assert item["surah"] == 1 and item["ayah"] == 1
    assert item["surah_name_ar"] == "الفاتحة"
    assert item["page"] == 1
    assert item["ayah_text"]

    note = client.put(
        "/api/quran/note",
        json={"surah": 1, "ayah": 1, "note": "  راجع المدود  "},
    )
    assert note.status_code == 200
    nbody = note.json()
    assert nbody["note"] == "راجع المدود"
    assert len(nbody["notes"]) == 1
    assert nbody["notes"][0]["note"] == "راجع المدود"
    assert nbody["notes"][0]["page"] == 1

    # Persist across a fresh storage instance (same DB path).
    db2 = LocalStorage(tmp_path / "saved.db")
    saved = db2.get_quran_saved()
    assert len(saved["favorites"]) == 1
    assert saved["notes"][0]["note"] == "راجع المدود"

    # Remove favorite and note.
    unfav = client.post(
        "/api/quran/favorite",
        json={"surah": 1, "ayah": 1, "favorite": False},
    )
    assert unfav.json()["favorite"] is False
    assert unfav.json()["favorites"] == []

    deleted = client.put(
        "/api/quran/note",
        json={"surah": 1, "ayah": 1, "note": "   "},
    )
    assert deleted.json()["note"] is None
    assert deleted.json()["notes"] == []

    # Validation: invalid ayah rejected.
    bad = client.post("/api/quran/favorite", json={"surah": 1, "ayah": 99, "favorite": True})
    assert bad.status_code == 400
    bad_note = client.put(
        "/api/quran/note",
        json={"surah": 1, "ayah": 99, "note": "x"},
    )
    assert bad_note.status_code == 400
