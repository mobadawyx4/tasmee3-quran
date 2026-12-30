"""Tests for accepted Hafs variants, calm sensitivity, false-alarm reports, and mic calibration."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.asr import TranscribedWord
from tasmee3.engine.compare import compare_recitation
from tasmee3.engine.variants import is_accepted_variant
from tasmee3.quran_text import Ayah
from tasmee3.storage import LocalStorage


def test_accepted_hafs_variants_never_marked_wrong():
    # Basmala, alif khanjariyya, sad/seen, waqf taa marbuta, tanween, idgham
    assert is_accepted_variant("بِسْمِ", "باسم", is_basmala=True)
    assert is_accepted_variant("الرَّحْمَٰنِ", "الرحمان", is_basmala=True)
    assert is_accepted_variant("الصِّرَاطَ", "السراط")
    assert is_accepted_variant("الصَّلَاةَ", "الصلاه")
    assert is_accepted_variant("عَلِيمًا", "عليم", is_ayah_end=True)
    assert is_accepted_variant("مِن", "مم")
    assert is_accepted_variant("السَّمَاوَاتِ", "السموات")
    assert is_accepted_variant("ذَٰلِكَ", "ذالك")

    # Deliberate word mistakes MUST NOT be accepted
    assert not is_accepted_variant("الرَّحِيمِ", "العظيم")
    assert not is_accepted_variant("الْحَمْدُ", "الشكر")
    assert not is_accepted_variant("الْمُسْتَقِيمَ", "الطويل")


def test_calm_sensitivity_marks_borderline_amber_never_red():
    ayat = [Ayah(surah=1, ayah=2, text="الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ")]
    # Borderline confidence (0.62) on a misheard word:
    # - In "calm" (default): amber ("uncertain"), NOT red ("substituted")
    # - In "strict": red ("substituted")
    tw = [
        TranscribedWord("الحمد", 0.95, 0.95, 1),
        TranscribedWord("لله", 0.95, 0.95, 1),
        TranscribedWord("رب", 0.95, 0.95, 1),
        TranscribedWord("العاملين", 0.62, 0.62, 1),
    ]
    calm = compare_recitation(ayat, tw, alert_sensitivity="calm")
    strict = compare_recitation(ayat, tw, alert_sensitivity="strict")

    assert calm.counts["substituted"] == 0
    assert calm.counts["uncertain"] == 1
    assert strict.counts["substituted"] == 1


def test_false_alarm_report_and_mic_calibration_api(tmp_path: Path):
    storage = LocalStorage(db_path=tmp_path / "test.db")
    app = create_app(storage=storage)
    client = TestClient(app)

    # Default alert_sensitivity is "calm"
    s = client.get("/api/settings").json()
    assert s["alert_sensitivity"] == "calm"
    assert s["mic_calibrated"] is False

    # Submit a local false-alarm report ("دي مش غلطة")
    r = client.post(
        "/api/false-alarms",
        json={
            "surah": 1,
            "ayah": 6,
            "expected_word": "الصِّرَاطَ",
            "heard_phonemes": "السراط",
            "strictness_mode": "normal",
            "alert_sensitivity": "calm",
            "confidence": 0.64,
        },
    )
    assert r.status_code == 200
    assert r.json()["expected_word"] == "الصِّرَاطَ"

    # Export/list local reports
    listed = client.get("/api/false-alarms").json()["reports"]
    assert len(listed) == 1
    assert listed[0]["heard_phonemes"] == "السراط"

    # Calibrate mic (too quiet -> boosts gain, marks calibrated)
    cal = client.post(
        "/api/calibrate-mic",
        json={"rms_db": -42.0, "noise_floor_db": -62.0, "peak_db": -22.0},
    )
    assert cal.status_code == 200
    cdata = cal.json()
    assert cdata["status"] == "too_quiet"
    assert cdata["mic_gain"] > 1.5

    s2 = client.get("/api/settings").json()
    assert s2["mic_calibrated"] is True
    assert s2["mic_gain"] == cdata["mic_gain"]
