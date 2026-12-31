"""Integration tests for FastAPI endpoints, settings, history, and privacy guarantees."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.asr import TranscribedWord, TranscriptionResult
from tasmee3.model_manager import ModelManager
from tasmee3.storage import LocalStorage


def _make_dummy_wav_bytes(duration_s: float = 0.5, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    n = int(duration_s * sr)
    samples = np.zeros(n, dtype=np.int16)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    return buf.getvalue()


class _FakeReadyModelManager(ModelManager):
    def __init__(self, tmp_path: Path):
        self._fake_path = tmp_path / "fake-model.bin"
        self._fake_path.write_bytes(b"ok")
        super().__init__(model_path=self._fake_path)

    def is_ready(self, verify_checksum: bool = False) -> bool:
        return True

    def get_status(self) -> dict:
        return {
            "status": "ready",
            "model_name": "fake",
            "filename": "fake-model.bin",
            "model_path": str(self._fake_path),
            "downloaded_bytes": 100,
            "total_bytes": 100,
            "percent": 100.0,
            "sha256_verified": True,
            "error": None,
        }


class _FakeMissingModelManager(ModelManager):
    def __init__(self, tmp_path: Path):
        super().__init__(model_path=tmp_path / "does-not-exist.bin")


class _StubTranscriber:
    def __init__(self, words: list[TranscribedWord]):
        self._words = words

    def transcribe_array(self, audio: np.ndarray) -> TranscriptionResult:
        raw = " ".join(w.text for w in self._words)
        mean_c = sum(w.confidence for w in self._words) / len(self._words) if self._words else 0.0
        return TranscriptionResult(
            raw_text=raw,
            words=tuple(self._words),
            mean_confidence=mean_c,
            duration_seconds=round(len(audio) / 16000.0, 2),
        )


def test_index_is_arabic_rtl_offline_with_no_tajweed_disclaimer(tmp_path: Path):
    app = create_app(
        model_manager=_FakeReadyModelManager(tmp_path),
        storage=LocalStorage(tmp_path / "h.db"),
    )
    client = TestClient(app)
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    assert 'lang="ar" dir="rtl" data-theme="light"' in html
    assert "التجويد" in html
    assert "سمّع تاني" in html
    assert "اسمع الآية صح" in html
    # Clean modern Mushaf reader & Home screen elements
    assert "view-home" in html
    assert "view-reader" in html
    assert "mushaf-page" in html
    assert "mushaf-flow" in html
    assert "home-surah-search" in html
    assert "تابع من حيث توقفت" in html
    assert "تلميح" in html
    assert "قلت:" in html
    assert "التالية:" in html
    # Ensure zero external CDN stylesheets/scripts (fully offline UI)
    assert "https://cdn" not in html
    assert "fonts.googleapis.com" not in html

    # Bundled offline Quranic font is served locally
    font_res = client.get("/static/fonts/AmiriQuran-Regular.ttf")
    assert font_res.status_code == 200
    assert len(font_res.content) > 50_000

    # Invalid ayah on /api/listen returns 400
    bad_listen = client.get("/api/listen?surah=112&ayah=99")
    assert bad_listen.status_code == 400


def test_health_surahs_and_ayat_endpoints(tmp_path: Path):
    app = create_app(
        model_manager=_FakeReadyModelManager(tmp_path),
        storage=LocalStorage(tmp_path / "h.db"),
    )
    client = TestClient(app)

    h = client.get("/api/health").json()
    assert h["status"] == "ok"
    assert h["surah_count"] == 114
    assert h["total_ayah_count"] == 6236

    surahs = client.get("/api/surahs").json()["surahs"]
    assert len(surahs) == 114
    assert surahs[0]["name_ar"] == "الفاتحة"

    ayat_res = client.get("/api/ayat?surah=112&start=1&end=4")
    assert ayat_res.status_code == 200
    data = ayat_res.json()
    assert len(data["ayat"]) == 4
    assert len(data["words"]) == 15
    assert data["words"][3]["is_ayah_end"] is True
    assert data["has_optional_basmala"] is True
    assert data["juz"] == 30
    assert data["page"] == 604

    baq_res = client.get("/api/ayat?surah=2&start=1&end=5").json()
    assert baq_res["juz"] == 1
    assert baq_res["page"] == 2

    bad = client.get("/api/ayat?surah=112&start=5&end=6")
    assert bad.status_code == 400


def test_check_returns_503_when_model_missing(tmp_path: Path):
    app = create_app(
        model_manager=_FakeMissingModelManager(tmp_path),
        storage=LocalStorage(tmp_path / "h.db"),
    )
    client = TestClient(app)
    res = client.post(
        "/api/check",
        files={"audio": ("rec.wav", _make_dummy_wav_bytes(), "audio/wav")},
        data={"surah": "112", "start_ayah": "1", "end_ayah": "4"},
    )
    assert res.status_code == 503


def test_check_settings_and_history_lifecycle(tmp_path: Path):
    stub_words = [
        TranscribedWord("قُلْ", 0.99, 0.99, 2),
        TranscribedWord("هُوَ", 0.99, 0.99, 2),
        TranscribedWord("اللَّهُ", 0.99, 0.99, 2),
        TranscribedWord("أَحَدٌ", 0.99, 0.99, 2),
    ]
    storage = LocalStorage(tmp_path / "h.db")
    app = create_app(
        model_manager=_FakeReadyModelManager(tmp_path),
        transcriber=_StubTranscriber(stub_words),
        storage=storage,
    )
    client = TestClient(app)

    # Privacy default: save_recordings is False
    s0 = client.get("/api/settings").json()
    assert s0["save_recordings"] is False
    assert s0["mode"] == "normal"

    # Update settings to strict
    s1 = client.patch("/api/settings", json={"mode": "strict", "confidence_threshold": 0.6}).json()
    assert s1["mode"] == "strict"
    assert s1["confidence_threshold"] == 0.6

    # Run a check
    res = client.post(
        "/api/check",
        files={"audio": ("rec.wav", _make_dummy_wav_bytes(), "audio/wav")},
        data={"surah": "112", "start_ayah": "1", "end_ayah": "1"},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["audio_deleted"] is True
    assert payload["report"]["score"] == 100.0
    sid = payload["session_id"]

    # History contains the session
    hist = client.get("/api/history").json()["sessions"]
    assert len(hist) == 1
    assert hist[0]["id"] == sid

    detail = client.get(f"/api/history/{sid}").json()
    assert detail["result"]["report"]["score"] == 100.0

    # Delete session
    del_res = client.delete(f"/api/history/{sid}")
    assert del_res.status_code == 200
    assert client.get("/api/history").json()["sessions"] == []


def test_root_gzip_and_versioned_static_cache(tmp_path: Path):
    app = create_app(
        model_manager=_FakeMissingModelManager(tmp_path),
        storage=LocalStorage(tmp_path / "h.db"),
    )
    client = TestClient(app)

    root = client.get("/", headers={"Accept-Encoding": "gzip"})
    assert root.status_code == 200
    assert root.headers.get("content-encoding") == "gzip"
    assert root.headers.get("cache-control") == "no-store"

    import re

    match = re.search(r"/static/app\.js\?v=[0-9a-f]+", root.text)
    assert match is not None, "index.html should reference a versioned app.js"
    js = client.get(match.group(0), headers={"Accept-Encoding": "gzip"})
    assert js.status_code == 200
    assert js.headers.get("cache-control") == "public, max-age=31536000, immutable"
    assert "javascript" in js.headers.get("content-type", "")

    unversioned = client.get("/static/styles.css")
    assert unversioned.status_code == 200
    assert unversioned.headers.get("cache-control") == "public, max-age=86400"


def test_privacy_storage_and_full_wipe_preserves_settings(tmp_path: Path):
    storage = LocalStorage(tmp_path / "h.db")
    app = create_app(
        model_manager=_FakeMissingModelManager(tmp_path),
        storage=storage,
    )
    client = TestClient(app)

    # Persist app settings that must survive the wipe.
    client.patch("/api/settings", json={"mode": "strict", "reciter": "husary"})

    # Seed every category of user data.
    storage.save_session(
        surah=112,
        surah_name_ar="الإخلاص",
        start_ayah=1,
        end_ayah=1,
        mode="normal",
        score=100.0,
        counts={"correct": 4, "missing": 0, "extra": 0, "substituted": 0, "uncertain": 0},
        duration_seconds=1.0,
        raw_transcription="قل هو الله أحد",
        result_payload={"report": {"score": 100.0}},
    )
    storage.record_mistakes(
        surah=112,
        surah_name_ar="الإخلاص",
        word_diffs=[
            {"ayah": 1, "word_index_in_ayah": 0, "expected": "قُلْ", "actual": "قال", "status": "substituted"}
        ],
    )
    client.post(
        "/api/false-alarms",
        json={"surah": 112, "ayah": 1, "expected_word": "قُلْ", "heard_phonemes": "قال"},
    )
    client.post("/api/quran/favorite", json={"surah": 112, "ayah": 1, "favorite": True})
    client.put("/api/quran/note", json={"surah": 112, "ayah": 1, "note": "ملاحظة"})
    client.put(
        "/api/adhkar/progress/morning",
        json={"day": "2026-01-01", "current_index": 0, "counts": {"0": 1}},
    )
    client.post("/api/quran/read", json={"page": 1, "day": "2026-01-01", "read": True})

    usage = client.get("/api/privacy/storage").json()
    assert usage["total_bytes"] > 0
    assert usage["counts"]["sessions"] == 1
    assert usage["counts"]["mistakes"] == 1
    assert usage["counts"]["false_alarm_reports"] == 1
    assert usage["counts"]["quran_favorites"] == 1
    assert usage["counts"]["quran_notes"] == 1

    wiped = client.post("/api/privacy/wipe").json()
    assert wiped["wiped"] is True
    after = client.get("/api/privacy/storage").json()
    assert after["counts"] == {
        "sessions": 0,
        "mistakes": 0,
        "false_alarm_reports": 0,
        "adhkar_days": 0,
        "quran_days": 0,
        "quran_favorites": 0,
        "quran_notes": 0,
    }
    assert client.get("/api/history").json()["sessions"] == []
    assert client.get("/api/false-alarms").json()["reports"] == []
    settings = client.get("/api/settings").json()
    assert settings["mode"] == "strict"
    assert settings["reciter"] == "husary"


def test_online_tasmee_settings_defaults_persist_and_validate(tmp_path: Path):
    db_path = tmp_path / "online-settings.db"
    storage = LocalStorage(db_path)
    app = create_app(
        model_manager=_FakeMissingModelManager(tmp_path),
        storage=storage,
    )
    client = TestClient(app)

    s0 = client.get("/api/settings").json()
    assert s0["tasmee_mode"] == "offline"
    assert s0["online_consent"] is False

    r_patch = client.patch(
        "/api/settings",
        json={"tasmee_mode": "online", "online_consent": True},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["tasmee_mode"] == "online"
    assert r_patch.json()["online_consent"] is True

    r_bad = client.patch("/api/settings", json={"tasmee_mode": "cloud-magic"})
    assert r_bad.status_code == 400
    # Invalid update must not clobber existing values.
    s1 = client.get("/api/settings").json()
    assert s1["tasmee_mode"] == "online"
    assert s1["online_consent"] is True

    # Settings survive a fresh storage instance (app restart).
    restarted = LocalStorage(db_path)
    s2 = restarted.get_settings()
    assert s2["tasmee_mode"] == "online"
    assert s2["online_consent"] is True
