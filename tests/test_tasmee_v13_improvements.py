"""Tests for v1.3.0 Tasmee improvements:
1. Audio preprocessing (90 Hz HPF + calibrated mic_gain + RMS lift + tanh soft-clip)
2. Live-vs-final beep consistency (calm sensitivity + amber never beeps)
3. Pause & resume waqf/ibtida repeat tolerance (0 false extra in all modes incl. strict)
"""

from __future__ import annotations

import numpy as np
import pytest

from tasmee3.asr import TranscribedWord
from tasmee3.audio_prep import preprocess_pcm
from tasmee3.engine.compare import compare_recitation
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.quran_text import Ayah


def test_audio_prep_removes_dc_and_low_hum_while_preserving_speech():
    sr = 16_000
    t = np.arange(sr, dtype=np.float32) / sr
    # DC offset (0.2) + 50 Hz fan hum (0.15)
    hum = 0.20 + 0.15 * np.sin(2 * np.pi * 50.0 * t)
    cleaned_hum = preprocess_pcm(hum, sample_rate=sr, mic_gain=1.0, hpf_hz=90.0)
    # DC removed (mean near 0) and 50 Hz attenuated
    assert abs(float(np.mean(cleaned_hum))) < 0.01
    assert float(np.sqrt(np.mean(cleaned_hum**2))) < float(np.sqrt(np.mean(hum**2))) * 0.7

    # Quiet 600 Hz speech tone boosted by mic_gain=2.5 without hard clipping
    speech = 0.02 * np.sin(2 * np.pi * 600.0 * t)
    boosted = preprocess_pcm(speech, sample_rate=sr, mic_gain=2.5, hpf_hz=90.0)
    assert float(np.sqrt(np.mean(boosted**2))) > float(np.sqrt(np.mean(speech**2))) * 2.0

    # Loud signal soft-clipped safely below 1.0
    loud = 1.5 * np.sin(2 * np.pi * 600.0 * t)
    clipped = preprocess_pcm(loud, sample_rate=sr, mic_gain=2.0, hpf_hz=90.0)
    assert float(np.max(np.abs(clipped))) <= 0.96


def test_live_vs_final_beep_consistency_amber_never_beeps():
    ayat = [Ayah(1, 2, "الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ")]
    session = LiveRecitationSession(
        session_id="test-calm",
        ayat=ayat,
        surah_name_ar="الفاتحة",
        mode="strict",
        alert_sensitivity="calm",
    )
    # Borderline confidence (0.62) on misheard word -> amber uncertain, ZERO beeps!
    snap = session.process_chunk_words(
        [
            TranscribedWord("الحمد", 0.95, 0.95, 1),
            TranscribedWord("لله", 0.95, 0.95, 1),
            TranscribedWord("رب", 0.95, 0.95, 1),
            TranscribedWord("العاملين", 0.62, 0.62, 1),
        ]
    )
    assert snap.should_alert is False
    assert snap.alerts == []

    # Final report also marks it amber (uncertain), 0 substituted -> 100% consistent
    final = compare_recitation(
        ayat,
        [
            TranscribedWord("الحمد", 0.95, 0.95, 1),
            TranscribedWord("لله", 0.95, 0.95, 1),
            TranscribedWord("رب", 0.95, 0.95, 1),
            TranscribedWord("العاملين", 0.62, 0.62, 1),
        ],
        alert_sensitivity="calm",
    )
    assert final.counts["substituted"] == 0
    assert final.counts["uncertain"] == 1


@pytest.mark.parametrize("mode", ["light", "normal", "strict"])
def test_pause_resume_repeating_last_two_words_never_extra_or_penalized(mode: str):
    ayat = [Ayah(2, 2, "ذَٰلِكَ الْكِتَابُ لَا رَيْبَ فِيهِ هُدًى لِّلْمُتَّقِينَ")]
    session = LiveRecitationSession(
        session_id=f"test-waqf-{mode}",
        ayat=ayat,
        surah_name_ar="البقرة",
        mode=mode,
        alert_sensitivity="calm",
    )
    # Chunk 1: recite first 4 words then pause
    s1 = session.process_chunk_words(
        [
            TranscribedWord("ذلك", 0.95, 0.95, 1),
            TranscribedWord("الكتاب", 0.95, 0.95, 1),
            TranscribedWord("لا", 0.95, 0.95, 1),
            TranscribedWord("ريب", 0.95, 0.95, 1),
        ]
    )
    assert s1.should_alert is False

    # Chunk 2: after pause, repeat last 2 words ("لا ريب") to reconnect, then continue
    s2 = session.process_chunk_words(
        [
            TranscribedWord("لا", 0.95, 0.95, 1),
            TranscribedWord("ريب", 0.95, 0.95, 1),
            TranscribedWord("فيه", 0.95, 0.95, 1),
            TranscribedWord("هدى", 0.95, 0.95, 1),
            TranscribedWord("للمتقين", 0.95, 0.95, 1),
        ]
    )
    assert s2.should_alert is False
    assert session.extra_words == []
    assert session.pointer == len(session.slots)
