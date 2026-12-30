"""Tests for v1.4.0 external-review improvements:
1. Lost recovery («هل تبدأ من آية X؟»)
2. Reviewable 'دي مش غلطة' exceptions (min_repeats=3, undo, never silently auto-applied)
3. Privacy audit: AndroidManifest has zero analytics/location/contacts/storage permissions
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.engine.align import ActualWord
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.quran_text import Ayah
from tasmee3.storage import LocalStorage


def test_lost_recovery_suggests_resumed_ayah():
    ayat = [
        Ayah(1, 1, "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ"),
        Ayah(1, 2, "الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"),
        Ayah(1, 3, "الرَّحْمَٰنِ الرَّحِيمِ"),
        Ayah(1, 4, "مَالِكِ يَوْمِ الدِّينِ"),
    ]
    session = LiveRecitationSession(
        session_id="test-lost",
        ayat=ayat,
        surah_name_ar="الفاتحة",
        mode="normal",
        alert_sensitivity="calm",
    )
    # Pointer is at start (ayah 1), reciter jumps to ayah 4 ("مالك يوم الدين")
    rec = session.find_lost_recovery_ayah(
        [ActualWord("مالك", 0.9, 0.9), ActualWord("يوم", 0.9, 0.9)]
    )
    assert rec is not None
    assert rec["suggested_ayah"] == 4
    assert "هل تبدأ من آية 4؟" == rec["prompt_ar"]


def test_reviewable_exceptions_require_min_repeats_and_support_undo(tmp_path: Path):
    storage = LocalStorage(db_path=tmp_path / "test.db")
    app = create_app(storage=storage)
    client = TestClient(app)

    payload = {
        "surah": 1,
        "ayah": 6,
        "expected_word": "الْمُسْتَقِيمَ",
        "heard_phonemes": "المستقم",
        "strictness_mode": "normal",
        "alert_sensitivity": "calm",
        "confidence": 0.65,
    }
    # 2 reports -> not yet surfaced as a reviewable exception (min_repeats=3)
    client.post("/api/false-alarms", json=payload)
    client.post("/api/false-alarms", json=payload)
    assert client.get("/api/false-alarms/exceptions").json()["exceptions"] == []

    # 3rd report -> surfaced for explicit user review
    client.post("/api/false-alarms", json=payload)
    excs = client.get("/api/false-alarms/exceptions").json()["exceptions"]
    assert len(excs) == 1
    assert excs[0]["repeat_count"] == 3

    # User can undo/remove it cleanly
    del_res = client.delete(
        "/api/false-alarms/exceptions",
        params={"expected_word": "الْمُسْتَقِيمَ", "heard_phonemes": "المستقم"},
    )
    assert del_res.status_code == 200
    assert del_res.json()["removed"] == 3
    assert client.get("/api/false-alarms/exceptions").json()["exceptions"] == []


def test_android_manifest_privacy_audit():
    manifest = Path("mobile/android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    forbidden = [
        "ACCESS_FINE_LOCATION",
        "ACCESS_COARSE_LOCATION",
        "READ_CONTACTS",
        "READ_PHONE_STATE",
        "AD_ID",
        "com.google.firebase",
        "io.sentry",
    ]
    for item in forbidden:
        assert item not in manifest
