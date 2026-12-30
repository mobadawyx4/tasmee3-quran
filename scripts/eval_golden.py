#!/usr/bin/env python3
"""Phase 1 head-to-head evaluation: current Whisper engine vs Golden Quran tasmee-engine.

All audio inputs are identical WAV files shared by both engines. Golden is imported from a
local checkout at ``GOLDEN_ROOT`` (default /tmp/opencode/golden-tasmee). No shipped app files
are modified by this script.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

GOLDEN_ROOT = Path(os.environ.get("GOLDEN_ROOT", "/tmp/opencode/golden-tasmee"))
sys.path.insert(0, str(GOLDEN_ROOT / "python"))

import tasmee  # noqa: E402

from tasmee3.asr import QuranTranscriber, TranscribedWord  # noqa: E402
from tasmee3.engine.compare import compare_recitation  # noqa: E402
from tasmee3.engine.live import LiveRecitationSession  # noqa: E402
from tasmee3.engine.similar_verse import get_similar_verse_index  # noqa: E402
from tasmee3.quran_text import get_quran_corpus  # noqa: E402

OUT_DIR = PROJECT_ROOT / "tmp_eval" / "golden_eval"
WAV_DIR = OUT_DIR / "wav"
MP3_DIR = PROJECT_ROOT / "tmp_eval" / "eval_mp3"
EXISTING_WAV_DIR = PROJECT_ROOT / "tmp_eval" / "eval_wav"
RESULTS_PATH = PROJECT_ROOT / "tmp_eval" / "golden_head_to_head.json"
SR = 16000

PASSAGES = [
    ("Al-Fatiha 1:1-7 (Husary)", "Husary_128kbps", 1, 1, 7),
    ("Al-Fatiha 1:1-7 (Alafasy)", "Alafasy_128kbps", 1, 1, 7),
    ("Al-Baqarah 2:1-5 (Husary)", "Husary_128kbps", 2, 1, 5),
    ("Ayat al-Kursi 2:255 (Alafasy)", "Alafasy_128kbps", 2, 255, 255),
    ("Ad-Duha 93:1-11 (Alafasy)", "Alafasy_128kbps", 93, 1, 11),
    ("Al-Asr 103:1-3 (Husary)", "Husary_128kbps", 103, 1, 3),
    ("Al-Kawthar 108:1-3 (Husary)", "Husary_128kbps", 108, 1, 3),
    ("Al-Kafirun 109:1-6 (Alafasy)", "Alafasy_128kbps", 109, 1, 6),
    ("An-Nasr 110:1-3 (Husary)", "Husary_128kbps", 110, 1, 3),
    ("Al-Ikhlas 112:1-4 (Alafasy)", "Alafasy_128kbps", 112, 1, 4),
    ("Al-Falaq 113:1-5 (Husary)", "Husary_128kbps", 113, 1, 5),
    ("An-Nas 114:1-6 (Alafasy)", "Alafasy_128kbps", 114, 1, 6),
]

B1_CASES = [
    ("Missing Ayah 3 in Al-Fatiha 1:1-4", 1, 1, 4, "missing", [3]),
    ("Missing Ayah 2 in Al-Ikhlas 112:1-4", 112, 1, 4, "missing", [2]),
    ("Missing Ayah 2 in Al-Kawthar 108:1-3", 108, 1, 3, "missing", [2]),
    ("Missing Ayah 3 in Al-Kafirun 109:1-6 (similar ayat)", 109, 1, 6, "missing", [3]),
    ("Extra repeated Ayah 2 in Al-Ikhlas 112:1-4", 112, 1, 4, "extra", []),
    ("Extra repeated Ayah 3 in Al-Fatiha 1:1-4", 1, 1, 4, "extra", []),
    ("Substituted Ayah 2 (Falaq 113:2 spliced into Ikhlas 112:1-4)", 112, 1, 4, "substituted", [2]),
    ("Substituted Ayah 2 (Nas 114:3 spliced into Nas 114:1-3)", 114, 1, 3, "substituted", [2]),
]

# ---- audio helpers ---------------------------------------------------------------------------

def load_pcm16(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, path
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def write_pcm16(path: Path, samples: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples, -1.0, 1.0)
    data = np.round(clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def decode_mp3(path: Path) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def active_bounds(a: np.ndarray, frame: int = 160, ratio: float = 0.08) -> tuple[int, int]:
    n = len(a) // frame
    if n <= 0:
        return 0, len(a)
    rms = np.sqrt(np.mean(a[: n * frame].reshape(n, frame) ** 2, axis=1))
    th = max(0.003, float(np.percentile(rms, 85)) * ratio)
    idx = np.where(rms > th)[0]
    if len(idx) == 0:
        return 0, len(a)
    return max(0, int(idx[0]) * frame - 160), min(len(a), (int(idx[-1]) + 1) * frame + 160)


def trim_active(a: np.ndarray) -> np.ndarray:
    s, e = active_bounds(a)
    return a[s:e]


def insert_pause_at_dip(a: np.ndarray, pause_s: float = 1.2) -> np.ndarray:
    """Lengthen an existing internal quiet dip in the middle of a clip to a real pause."""
    frame = 160
    n = len(a) // frame
    rms = np.sqrt(np.mean(a[: n * frame].reshape(n, frame) ** 2, axis=1))
    lo, hi = max(1, int(n * 0.25)), max(2, min(n - 1, int(n * 0.85)))
    seg = rms[lo:hi]
    # prefer the longest contiguous quiet run; otherwise the deepest frame
    th = max(0.004, float(np.percentile(rms, 85)) * 0.12)
    best = None
    i = lo
    while i < hi:
        if seg[i - lo] < th:
            j = i
            while j < hi and seg[j - lo] < th:
                j += 1
            if best is None or (j - i) > (best[1] - best[0]):
                best = (i, j)
            i = j
        else:
            i += 1
    if best is None:
        frame_idx = lo + int(np.argmin(seg))
        cut = frame_idx * frame
        cut_end = cut + frame
    else:
        cut = ((best[0] + best[1]) // 2) * frame
        cut_end = cut
    silence = np.zeros(int(pause_s * SR), dtype=np.float32)
    return np.concatenate([a[:cut], silence, a[cut_end:]])


def time_stretch(src: Path, dst: Path, tempo: float) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter:a", f"atempo={tempo}",
         "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(dst)],
        check=True,
    )


def add_noise(src: Path, dst: Path, snr_db: float, color: str, seed: int) -> None:
    a = load_pcm16(src)
    s, e = active_bounds(a)
    speech_rms = float(np.sqrt(np.mean(a[s:e] ** 2)))
    rng = np.random.default_rng(seed)
    n = rng.normal(0.0, 1.0, size=len(a)).astype(np.float32)
    if color == "pink":
        spec = np.fft.rfft(n)
        freqs = np.fft.rfftfreq(len(n), d=1.0 / SR)
        spec /= np.sqrt(np.maximum(freqs, 20.0))
        spec[0] = 0
        n = np.fft.irfft(spec, n=len(n)).astype(np.float32)
    n -= n.mean()
    n *= speech_rms / (10.0 ** (snr_db / 20.0)) / max(1e-9, float(np.sqrt(np.mean(n ** 2))))
    out = a + n
    peak = float(np.max(np.abs(out)))
    if peak > 0.98:
        out *= 0.98 / peak
    write_pcm16(dst, out)


def build_corpus() -> list[dict[str, Any]]:
    """Build the identical-input variant corpus and return its metadata."""
    WAV_DIR.mkdir(parents=True, exist_ok=True)
    variants: list[dict[str, Any]] = []

    # Continuous multi-ayah: individual ayah clips trimmed of leading/trailing silence and
    # concatenated with zero inserted gap.
    for label, reciter, surah, first, last, slug in [
        ("Continuous multi-ayah without pauses: Al-Fatiha 1:1-7 (Husary)", "Husary_128kbps", 1, 1, 7, "continuous_fatiha_husary_1_7"),
        ("Continuous multi-ayah without pauses: An-Nas 114:1-6 (Alafasy)", "Alafasy_128kbps", 114, 1, 6, "continuous_nas_alafasy_1_6"),
    ]:
        parts = []
        for ayah in range(first, last + 1):
            p = MP3_DIR / f"{reciter}_{surah:03d}{ayah:03d}.mp3"
            parts.append(trim_active(decode_mp3(p)))
            parts.append(np.zeros(80, dtype=np.float32))  # 5 ms guard against click, not a pause
        wav = WAV_DIR / f"{slug}.wav"
        write_pcm16(wav, np.concatenate(parts))
        variants.append({"slug": slug, "category": "continuous", "label": label, "wav": str(wav),
                         "surah": surah, "first": first, "last": last})

    # Fast hadr pace: ffmpeg atempo on the 16 kHz evaluation passage WAVs (pitch preserved).
    for label, src_name, surah, first, last, slug, tempo in [
        ("Fast hadr pace (1.35x): Al-Fatiha 1:1-7 (Husary)", "Husary_128kbps_s001_1_7.wav", 1, 1, 7, "fast135_fatiha_husary_1_7", 1.35),
        ("Fast hadr pace (1.35x): An-Nas 114:1-6 (Alafasy)", "Alafasy_128kbps_s114_1_6.wav", 114, 1, 6, "fast135_nas_alafasy_1_6", 1.35),
    ]:
        wav = WAV_DIR / f"{slug}.wav"
        time_stretch(EXISTING_WAV_DIR / src_name, wav, tempo)
        variants.append({"slug": slug, "category": "fast_pace", "label": label, "wav": str(wav),
                         "surah": surah, "first": first, "last": last, "tempo": tempo})

    # Mid-ayah pause: insert 1.2 s of real silence inside an existing word-boundary dip.
    for label, reciter, surah, first, last, pause_ayah, slug in [
        ("Mid-ayah 1.2 s pause: Al-Fatiha 1:1-7 (Husary)", "Husary_128kbps", 1, 1, 7, 4, "midpause_fatiha_husary_1_7"),
        ("Mid-ayah 1.2 s pause: Al-Kawthar 108:1-3 (Husary)", "Husary_128kbps", 108, 1, 3, 1, "midpause_kawthar_husary_1_3"),
    ]:
        parts = []
        for ayah in range(first, last + 1):
            clip = trim_active(decode_mp3(MP3_DIR / f"{reciter}_{surah:03d}{ayah:03d}.mp3"))
            if ayah == pause_ayah:
                clip = insert_pause_at_dip(clip, 1.2)
            parts.append(clip)
            parts.append(np.zeros(160, dtype=np.float32))
        wav = WAV_DIR / f"{slug}.wav"
        write_pcm16(wav, np.concatenate(parts))
        variants.append({"slug": slug, "category": "mid_ayah_pause", "label": label, "wav": str(wav),
                         "surah": surah, "first": first, "last": last, "pause_seconds": 1.2, "pause_ayah": pause_ayah})

    # Background-noise variants: deterministic white/pink noise at stated active-speech SNR.
    for label, src_name, surah, first, last, snr, color, slug in [
        ("Background white noise 20 dB SNR: Al-Fatiha 1:1-7 (Husary)", "Husary_128kbps_s001_1_7.wav", 1, 1, 7, 20.0, "white", "noise_white_20db_fatiha_husary_1_7"),
        ("Background pink noise 15 dB SNR: An-Nas 114:1-6 (Alafasy)", "Alafasy_128kbps_s114_1_6.wav", 114, 1, 6, 15.0, "pink", "noise_pink_15db_nas_alafasy_1_6"),
        ("Background white noise 10 dB SNR: Al-Ikhlas 112:1-4 (Alafasy)", "Alafasy_128kbps_s112_1_4.wav", 112, 1, 4, 10.0, "white", "noise_white_10db_ikhlas_alafasy_1_4"),
    ]:
        wav = WAV_DIR / f"{slug}.wav"
        add_noise(EXISTING_WAV_DIR / src_name, wav, snr, color, seed=20261230 + int(snr) + (1 if color == "pink" else 0))
        variants.append({"slug": slug, "category": "background_noise", "label": label, "wav": str(wav),
                         "surah": surah, "first": first, "last": last, "snr_db": snr, "noise_color": color})

    return variants


# ---- engine wrappers -------------------------------------------------------------------------

def golden_check(wav: str, surah: int, first: int, last: int) -> list[dict[str, Any]]:
    corpus = get_quran_corpus()
    res = tasmee.check(
        str(wav), surah, first, last,
        text=lambda ayah, _idx: corpus.get_ayat(surah, ayah, ayah)[0].text,
    )
    out = []
    for ay in res:
        for w in ay.words:
            out.append({
                "ayah": ay.number, "index": w.index, "expected": w.expected, "status": w.status,
                "reason": w.reason, "heard": w.heard, "excluded": w.excluded,
                "ayah_complete": ay.complete,
            })
    return out


def golden_summary(words: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(w["status"] for w in words)
    harakat_reasons = Counter(w["reason"] for w in words if w["status"] == "harakat")
    n = len(words)
    return {
        "words": n,
        "counts": dict(counts),
        "wrong": counts.get("wrong", 0),
        "harakat": counts.get("harakat", 0),
        "harakat_reasons": dict(harakat_reasons),
        "pending_or_current": counts.get("pending", 0) + counts.get("current", 0),
        "wrong_per_100_words": round(counts.get("wrong", 0) / n * 100.0, 2) if n else 0.0,
        "harakat_per_100_words": round(counts.get("harakat", 0) / n * 100.0, 2) if n else 0.0,
        "all_complete": all(w["ayah_complete"] for w in words) if words else False,
    }


def whisper_eval(wav: str, surah: int, first: int, last: int, transcriber: QuranTranscriber):
    corpus = get_quran_corpus()
    tr = transcriber.transcribe_file(Path(wav))
    rep = compare_recitation(corpus.get_ayat(surah, first, last), list(tr.words), mode="normal")
    counts = dict(rep.counts)
    red = counts.get("missing", 0) + counts.get("extra", 0) + counts.get("substituted", 0)
    n = rep.total_expected_words
    summary = {
        "words": n,
        "counts": counts,
        "red": red,
        "uncertain": counts.get("uncertain", 0),
        "diacritic_possible": counts.get("diacritic_possible", 0),
        "red_per_100_words": round(red / n * 100.0, 2) if n else 0.0,
        "diacritic_per_100_words": round(counts.get("diacritic_possible", 0) / n * 100.0, 2) if n else 0.0,
        "score": rep.score,
        "transcribed_text": rep.transcribed_text,
        "flagged": [
            {"status": w.status, "expected": w.expected, "actual": w.actual, "conf": w.confidence}
            for w in rep.words if w.status != "correct"
        ],
    }
    return summary, rep, tr


# ---- scripted tests --------------------------------------------------------------------------

def _tw(text: str) -> list[TranscribedWord]:
    return [TranscribedWord(w, 0.99, 0.99, 2) for w in text.split()]


def golden_words(surah: int, ayah: int) -> list[str]:
    span, cuts = tasmee._span(surah, ayah)
    edges = [0] + cuts
    return [span[edges[i]:edges[i + 1]] for i in range(len(cuts))]


def golden_ayah_text(surah: int, first: int, last: int) -> str:
    return "".join("".join(golden_words(surah, a)) for a in range(first, last + 1))


def golden_hear(surah: int, first: int, last: int, heard: str) -> dict[str, Any]:
    corpus = get_quran_corpus()
    c = tasmee.Checker(surah, first, last, text=lambda ayah, _idx: corpus.get_ayat(surah, ayah, ayah)[0].text)
    res = c.hear(heard)
    words = []
    for ay in res:
        for w in ay.words:
            words.append({"ayah": ay.number, "index": w.index, "expected": w.expected,
                          "status": w.status, "reason": w.reason, "heard": w.heard,
                          "ayah_complete": ay.complete})
    return {"done": c.done, "summary": golden_summary(words), "words": words}


def whisper_compare_scripted(surah: int, first: int, last: int, text: str) -> dict[str, Any]:
    corpus = get_quran_corpus()
    rep = compare_recitation(corpus.get_ayat(surah, first, last), _tw(text), mode="normal")
    return {
        "counts": dict(rep.counts),
        "score": rep.score,
        "flagged": [
            {"status": w.status, "expected": w.expected, "actual": w.actual}
            for w in rep.words if w.status != "correct"
        ],
    }


def whisper_live_scripted(surah: int, first: int, last: int, chunks: list[str]) -> dict[str, Any]:
    corpus = get_quran_corpus()
    sess = LiveRecitationSession(
        session_id="scripted-live", ayat=corpus.get_ayat(surah, first, last),
        surah_name_ar="", mode="normal",
    )
    outs = []
    for ch in chunks:
        o = sess.process_chunk_words(_tw(ch))
        outs.append({"pointer": o.pointer, "should_alert": o.should_alert, "alert_reason": o.alert_reason,
                     "word_statuses": [w["status"] for w in o.words]})
    rep = sess.finalize_report()
    return {"chunk_outputs": outs, "counts": dict(rep.counts), "score": rep.score}


def run_scripted(transcriber: QuranTranscriber, slip_audio: str) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    corpus = get_quran_corpus()

    # 1. skipped word
    w12 = golden_words(1, 2)
    whisper_text = "الْحَمْدُ لِلَّهِ الْعَالَمِينَ"
    gold_heard = w12[0] + w12[1] + w12[3]
    cases.append({
        "id": "skipped_word", "label": "Skipped word رَبِّ in Al-Fatiha 1:2", "category": "hard_error",
        "surah": 1, "first": 2, "last": 2,
        "whisper": whisper_compare_scripted(1, 2, 2, whisper_text),
        "golden": golden_hear(1, 2, 2, gold_heard),
        "expected": "red word (missing/wrong) at dropped word",
    })

    # 2. substituted word
    w108_1, w108_2 = golden_words(108, 1), golden_words(108, 2)
    whisper_text = "فَصَلِّ لِرَبِّكَ وَالْكَوْثَرَ"
    gold_heard = w108_2[0] + w108_2[1] + w108_1[2]
    cases.append({
        "id": "substituted_word", "label": "Substituted word وَالْكَوْثَرَ for وَانْحَرْ in Al-Kawthar 108:2", "category": "hard_error",
        "surah": 108, "first": 2, "last": 2,
        "whisper": whisper_compare_scripted(108, 2, 2, whisper_text),
        "golden": golden_hear(108, 2, 2, gold_heard),
        "expected": "red word at substituted word",
    })

    # 3. wrong short vowel (fatha -> kasra on الحمد)
    whisper_text = "الْحِمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"
    gold_heard = w12[0].replace("\u064e", "\u0650", 1) + "".join(w12[1:])
    cases.append({
        "id": "wrong_vowel", "label": "Wrong vowel: الْحِمْدُ instead of الْحَمْدُ in Al-Fatiha 1:2", "category": "harakat_yellow",
        "surah": 1, "first": 2, "last": 2,
        "whisper": whisper_compare_scripted(1, 2, 2, whisper_text),
        "golden": golden_hear(1, 2, 2, gold_heard),
        "expected": "yellow possible vowel issue, not red",
    })

    # 4. الضالين: shortened madd (diacritic/tajweed-level)
    w17 = golden_words(1, 7)
    gold_last_short = w17[8].replace("\u0627\u0627\u0627\u0627\u0627", "\u0627\u0627", 1)
    whisper_text = (
        "صِرَاطَ الَّذِينَ أَنْعَمْتَ عَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا الضَّالِينَ"
    )
    cases.append({
        "id": "dallin_short_madd", "label": "الضَّالِّينَ with madd held too short in Al-Fatiha 1:7", "category": "harakat_yellow",
        "surah": 1, "first": 7, "last": 7,
        "whisper": whisper_compare_scripted(1, 7, 7, whisper_text),
        "golden": golden_hear(1, 7, 7, "".join(w17[:8]) + gold_last_short),
        "expected": "yellow possible madd/vowel issue, not red",
    })

    # 5. الضالين: ض -> ظ consonant substitution (common recitation mistake)
    whisper_text = (
        "صِرَاطَ الَّذِينَ أَنْعَمْتَ عَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا الظَّالِّينَ"
    )
    gold_last_z = w17[8].replace("\u0636", "\u0638")
    cases.append({
        "id": "dallin_dad_to_za", "label": "الضَّالِّينَ mispronounced as الظَّالِّينَ (ض -> ظ) in Al-Fatiha 1:7", "category": "hard_error",
        "surah": 1, "first": 7, "last": 7,
        "whisper": whisper_compare_scripted(1, 7, 7, whisper_text),
        "golden": golden_hear(1, 7, 7, "".join(w17[:8]) + gold_last_z),
        "expected": "red word at الضالين (or honest yellow if treated as near-twin)",
    })

    # 6. repetition (same word repeated) - should be forgiven without a red mark
    whisper_text_rep = "فَصَلِّ لِرَبِّكَ وَانْحَرْ وَانْحَرْ"
    cases.append({
        "id": "repetition", "label": "Immediate repetition of وَانْحَرْ in Al-Kawthar 108:2", "category": "forgiveness",
        "surah": 108, "first": 2, "last": 2,
        "whisper": whisper_live_scripted(108, 2, 2, [whisper_text_rep]),
        "golden": golden_hear(108, 2, 2, "".join(w108_2) + w108_2[2]),
        "expected": "forgiven: all correct, no red alert",
    })

    # 7. self-correction: wrong word then immediately corrected
    whisper_chunks = ["فَصَلِّ لِرَبِّكَ وَالْحَرْثَ", "وَانْحَرْ"]
    gold_heard = w108_2[0] + w108_2[1] + w12[2] + w108_2[2]
    cases.append({
        "id": "self_correction", "label": "Self-correction: وَالْحَرْثَ then وَانْحَرْ in Al-Kawthar 108:2", "category": "forgiveness",
        "surah": 108, "first": 2, "last": 2,
        "whisper": whisper_live_scripted(108, 2, 2, whisper_chunks),
        "golden": golden_hear(108, 2, 2, gold_heard),
        "expected": "forgiven: corrected word ends correct, no lasting red",
    })

    # 8. similar-verse slip, identical audio input (nas_1_3_for_slip.wav is An-Nas 114:1-3)
    tr = transcriber.transcribe_file(Path(slip_audio))
    rep_slip = compare_recitation(corpus.get_ayat(113, 1, 3), list(tr.words), mode="normal")
    idx = get_similar_verse_index(corpus)
    slip = idx.detect_slip(
        expected_ayat=corpus.get_ayat(113, 1, 3), transcribed_text=rep_slip.transcribed_text,
        report_score=rep_slip.score,
        word_error_count=rep_slip.counts["missing"] + rep_slip.counts["substituted"] + rep_slip.counts["extra"],
    )
    gold_slip = golden_check(slip_audio, 113, 1, 3)
    cases.append({
        "id": "similar_verse_slip", "label": "Similar-verse slip: expected Al-Falaq 113:1-3, recited An-Nas 114:1-3 (same WAV)", "category": "hard_error",
        "surah": 113, "first": 1, "last": 3,
        "whisper": {
            "counts": dict(rep_slip.counts), "score": rep_slip.score,
            "similar_verse_slip": slip,
            "flagged": [{"status": w.status, "expected": w.expected, "actual": w.actual}
                        for w in rep_slip.words if w.status != "correct"],
        },
        "golden": {"words": gold_slip, "summary": golden_summary(gold_slip)},  # type: ignore[dict-item]
        "expected": "red errors and (Tasmee3) similar-verse slip notice matched to An-Nas",
    })
    return cases


# ---- live latency ----------------------------------------------------------------------------

def _stream_checker(surah: int, first: int, last: int, audio: np.ndarray, lead_s: float = 1.0) -> dict[str, Any]:
    """Feed audio in 100 ms chunks through Golden Checker and observe when grading finishes.

    Golden's C API asks callers to feed one second of silence first so its voice gate can measure
    room noise (see c/include/tasmee.h); the app must do the same or prepend lead silence.
    """
    corpus = get_quran_corpus()
    checker = tasmee.Checker(surah, first, last, text=lambda a, _i: corpus.get_ayat(surah, a, a)[0].text)
    step = int(0.1 * SR)
    per_chunk_ms: list[float] = []
    marked_time = None
    done_time = None
    for off in range(0, len(audio), step):
        chunk = audio[off:off + step]
        t0 = time.perf_counter()
        shown = checker.feed(chunk)
        dt = time.perf_counter() - t0
        per_chunk_ms.append(dt * 1000.0)
        t = (off + len(chunk)) / SR
        words = [w for a in shown for w in a.words]
        if marked_time is None and words and all(w.status in ("correct", "harakat", "wrong") for w in words):
            marked_time = t
        if checker.done and done_time is None:
            done_time = t
    t0 = time.perf_counter()
    shown = checker.end()
    per_chunk_ms.append((time.perf_counter() - t0) * 1000.0)
    if marked_time is None and all(w.status in ("correct", "harakat", "wrong") for a in shown for w in a.words):
        marked_time = len(audio) / SR
    return {
        "audio": audio,
        "shown": shown,
        "per_chunk_ms": per_chunk_ms,
        "marked_time": marked_time,
        "done_time": done_time,
        "done": checker.done,
        "lead_s": lead_s,
        "speech_end_time": lead_s + (len(audio) / SR - lead_s - 1.5),
    }


def measure_golden_streaming() -> dict[str, Any]:
    """100 ms streaming latency on individual ayat and continuous Al-Fatiha 1:1-7."""
    corpus = get_quran_corpus()
    per_chunk_ms: list[float] = []
    ayah_lags: list[dict[str, Any]] = []
    total_audio_s = 0.0
    total_compute_s = 0.0
    LEAD = 1.0
    TRAIL = 1.5
    for ayah in range(1, 8):
        p = MP3_DIR / f"Husary_128kbps_001{ayah:03d}.mp3"
        speech = trim_active(decode_mp3(p))
        audio = np.concatenate([np.zeros(int(LEAD * SR), dtype=np.float32), speech,
                                np.zeros(int(TRAIL * SR), dtype=np.float32)])
        r = _stream_checker(1, ayah, ayah, audio, lead_s=LEAD)
        speech_end_time = LEAD + len(speech) / SR
        per_chunk_ms.extend(r["per_chunk_ms"])
        total_compute_s += sum(r["per_chunk_ms"]) / 1000.0
        total_audio_s += len(audio) / SR
        shown = r["shown"]
        ayah_lags.append({
            "ayah": ayah,
            "speech_seconds": round(len(speech) / SR, 2),
            "all_words_marked": bool(r["done"]),
            "mark_time_after_speech_end_s": round(r["marked_time"] - speech_end_time, 2) if r["marked_time"] is not None else None,
            "done_after_speech_end_s": round(r["done_time"] - speech_end_time, 2) if r["done_time"] is not None else None,
            "word_count": sum(len(a.words) for a in shown),
            "flagged": [(w.expected, w.status, w.reason) for a in shown for w in a.words if w.status != "correct"],
        })
    # Continuous Al-Fatiha 1:1-7 (single streaming session across 7 ayat)
    parts = [decode_mp3(MP3_DIR / f"Husary_128kbps_001{ayah:03d}.mp3") for ayah in range(1, 8)]
    fatiha_audio = np.concatenate([np.zeros(int(LEAD * SR), dtype=np.float32)] + parts +
                                  [np.zeros(int(TRAIL * SR), dtype=np.float32)])
    continuous = _stream_checker(1, 1, 7, fatiha_audio, lead_s=LEAD)
    speech_end = LEAD + sum(len(x) for x in parts) / SR
    arr = np.array(per_chunk_ms)
    return {
        "chunks_measured": len(per_chunk_ms),
        "chunk_ms_mean": round(float(arr.mean()), 2),
        "chunk_ms_p50": round(float(np.percentile(arr, 50)), 2),
        "chunk_ms_p95": round(float(np.percentile(arr, 95)), 2),
        "chunk_ms_max": round(float(arr.max()), 2),
        "total_audio_seconds": round(total_audio_s, 2),
        "total_compute_seconds": round(total_compute_s, 3),
        "rtf": round(total_compute_s / total_audio_s, 4) if total_audio_s else None,
        "continuous_fatiha": {
            "done": continuous["done"],
            "words": sum(len(a.words) for a in continuous["shown"]),
            "last_mark_after_speech_end_s": round(continuous["marked_time"] - speech_end, 2) if continuous["marked_time"] is not None else None,
            "done_after_speech_end_s": round(continuous["done_time"] - speech_end, 2) if continuous["done_time"] is not None else None,
            "flagged": [(w.expected, w.status, w.reason) for a in continuous["shown"] for w in a.words if w.status != "correct"],
        },
        "ayah_lags": ayah_lags,
    }


def run_substitution_probe() -> dict[str, Any]:
    """Systematic single-consonant substitution probe on Al-Fatiha 1:7 (hear() level)."""
    w17 = golden_words(1, 7)
    base = "".join(w17)
    letters = "ءابتثجحخدذرزسشصضطظعغفقكلمنهوي"
    pairs_seen = []
    seen = set()
    for wi, word in enumerate(w17):
        for ch in word:
            if ch in letters and ch != "\u0627" and (wi, ch) not in seen:
                seen.add((wi, ch))
                pairs_seen.append((wi, ch))
    total = 0
    caught = 0
    forgiven: list[tuple[int, str, str, str]] = []
    offsets = [0]
    for word in w17:
        offsets.append(offsets[-1] + len(word))
    for wi, src in pairs_seen:
        for dst in letters:
            if dst == src or dst == "\u0627":
                continue
            new_word = w17[wi].replace(src, dst, 1)
            heard = base[: offsets[wi]] + new_word + base[offsets[wi + 1]:]
            res = golden_hear(1, 7, 7, heard)
            target = [w for w in res["words"] if w["ayah"] == 7 and w["index"] == wi]
            total += 1
            if target and target[0]["status"] in ("wrong", "harakat"):
                caught += 1
            else:
                forgiven.append((wi, src, dst, target[0]["status"] if target else "?"))
    from collections import Counter
    return {
        "word": "Al-Fatiha 1:7", "total_substitutions": total, "target_flagged": caught,
        "forgiven": total - caught,
        "forgiven_percent": round((total - caught) / total * 100.0, 1),
        "forgiven_near_twin_pairs": [
            f"{a}->{b}" for (wi, a, b, status) in forgiven
            if (a, b) in {("ض", "ظ"), ("ظ", "ض"), ("ض", "د"), ("د", "ض"), ("ص", "س"), ("س", "ص"),
                          ("ت", "ط"), ("ط", "ت"), ("ذ", "ظ"), ("ظ", "ذ"), ("ذ", "ز"), ("ز", "ذ"),
                          ("ث", "س"), ("س", "ث"), ("ث", "ت"), ("ت", "ث"), ("ك", "ق"), ("ق", "ك"),
                          ("ه", "ح"), ("ح", "ه"), ("ح", "خ"), ("خ", "ح"), ("غ", "خ"), ("خ", "غ"),
                          ("ا", "ع"), ("ع", "ا"), ("ه", "ت"), ("ت", "ه")}
        ],
        "most_common_forgiven_pairs": [f"{a}->{b}:{n}" for (a, b), n in Counter((a, b) for _, a, b, _ in forgiven).most_common(15)],
    }


def measure_whisper_live() -> dict[str, Any]:
    """Run the existing real live-mode API simulation (overlapping 3-5 s chunks) and parse it."""
    proc = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "simulate_live_mode.py")],
        capture_output=True, text=True, timeout=300, cwd=str(PROJECT_ROOT),
    )
    out = proc.stdout + proc.stderr
    rows = []
    for line in proc.stdout.splitlines():
        m = re.search(r"audio=\s*([\d.]+)s\s+latency=\s*([\d.]+)\s*ms\s+RTF=([\d.]+)x", line)
        if m:
            rows.append({"audio_s": float(m.group(1)), "latency_ms": float(m.group(2)), "rtf": float(m.group(3))})
    summary = {}
    m = re.search(r"min=([\d.]+) ms, mean=([\d.]+) ms, max=([\d.]+) ms \(mean audio chunk=([\d.]+)s\)", out)
    if m:
        summary = {"min_ms": float(m.group(1)), "mean_ms": float(m.group(2)),
                   "max_ms": float(m.group(3)), "mean_audio_chunk_s": float(m.group(4))}
    return {"returncode": proc.returncode, "chunks": rows, "summary": summary,
            "tail": "\n".join(out.splitlines()[-6:])}


# ---- resource workers ------------------------------------------------------------------------

def resource_worker(engine: str) -> int:
    wavs = [EXISTING_WAV_DIR / f"{rec}_s{s:03d}_{a}_{b}.wav" for _, rec, s, a, b in PASSAGES]
    t0 = time.perf_counter()
    if engine == "golden":
        model = tasmee.Model()
        load_s = time.perf_counter() - t0
        results = []
        for w, (_, _, s, a, b) in zip(wavs, PASSAGES):
            t = time.perf_counter()
            tasmee.check(str(w), s, a, b, model=model)
            results.append(time.perf_counter() - t)
        total_s = time.perf_counter() - t0
        print(json.dumps({"engine": "golden", "load_s": round(load_s, 3), "run_s": round(total_s, 3),
                          "per_file_s": [round(x, 3) for x in results]}))
    elif engine == "whisper":
        tr = QuranTranscriber()
        tr.warm_up()
        load_s = time.perf_counter() - t0
        results = []
        for w in wavs:
            t = time.perf_counter()
            tr.transcribe_file(w)
            results.append(time.perf_counter() - t)
        total_s = time.perf_counter() - t0
        print(json.dumps({"engine": "whisper", "load_s": round(load_s, 3), "run_s": round(total_s, 3),
                          "per_file_s": [round(x, 3) for x in results]}))
    else:
        raise SystemExit(f"unknown engine {engine}")
    return 0


def run_time_v(engine: str) -> dict[str, Any]:
    cmd = ["/usr/bin/time", "-v", sys.executable, str(Path(__file__).resolve()), "--worker", engine]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=600)
    stderr = proc.stderr
    rss = re.search(r"Maximum resident set size \(kbytes\): (\d+)", stderr)
    user = re.search(r"User time \(seconds\): ([\d.]+)", stderr)
    sys_t = re.search(r"System time \(seconds\): ([\d.]+)", stderr)
    wall = re.search(r"Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): ([\d:.]+)", stderr)
    payload = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                pass
    return {
        "returncode": proc.returncode,
        "worker": payload,
        "peak_rss_mb": round(int(rss.group(1)) / 1024.0, 1) if rss else None,
        "user_cpu_s": float(user.group(1)) if user else None,
        "sys_cpu_s": float(sys_t.group(1)) if sys_t else None,
        "wall_raw": wall.group(1) if wall else None,
    }


# ---- size report -----------------------------------------------------------------------------

def size_report() -> dict[str, Any]:
    import zipfile, zlib

    apk = PROJECT_ROOT / "mobile" / "builds" / "Tasmee3-Android.apk"
    comp: dict[str, dict[str, int]] = {}
    if apk.exists():
        with zipfile.ZipFile(apk) as z:
            for i in z.infolist():
                n = i.filename
                if "models/ggml" in n:
                    k = "whisper_model"
                elif n.startswith("assets/public/pyodide/"):
                    k = "pyodide"
                elif "libcapacitor_whisper.so" in n:
                    k = "whisper_native_so"
                elif "libc++_shared.so" in n:
                    k = "libcxx_shared"
                elif n.startswith("lib/"):
                    k = "other_native_libs"
                elif n.startswith("assets/public/"):
                    k = "other_web_assets"
                else:
                    k = "dex_manifest_other"
                e = comp.setdefault(k, {"uncompressed": 0, "compressed": 0})
                e["uncompressed"] += i.file_size
                e["compressed"] += i.compress_size

    golden_files = {
        "model_tsm": GOLDEN_ROOT / "Sources/TasmeeEngine/Model/tasmee/model.tsm",
        "word_spans_json": GOLDEN_ROOT / "Sources/TasmeeEngine/Resources/tasmee/word_spans.json",
        "tokens_txt": GOLDEN_ROOT / "Sources/TasmeeEngine/Resources/tasmee/tokens.txt",
    }
    golden = {}
    for k, p in golden_files.items():
        raw = p.read_bytes()
        golden[k] = {"uncompressed": len(raw), "zlib": len(zlib.compress(raw, 9)), "path": str(p)}
    golden_so = Path("/tmp/opencode/golden-android-arm64/libtasmee.so")
    if golden_so.exists():
        raw = golden_so.read_bytes()
        golden["libtasmee_arm64_stripped_so"] = {
            "uncompressed": len(raw), "zlib": len(zlib.compress(raw, 9)), "path": str(golden_so)
        }
    return {
        "apk_path": str(apk),
        "apk_size_bytes": apk.stat().st_size if apk.exists() else None,
        "apk_components": comp,
        "golden_components": golden,
    }


# ---- main ------------------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=["golden", "whisper"], help=argparse.SUPPRESS)
    parser.add_argument("--skip-resources", action="store_true")
    parser.add_argument("--skip-live", action="store_true")
    args = parser.parse_args()
    if args.worker:
        return resource_worker(args.worker)

    corpus = get_quran_corpus()
    transcriber = QuranTranscriber()
    transcriber.warm_up()
    variants = build_corpus()
    report: dict[str, Any] = {
        "golden_commit": subprocess.run(
            ["git", "-C", str(GOLDEN_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
        "golden_version": tasmee.__version__,
    }

    # ---- Track A ----
    print("=== TRACK A: 12 EveryAyah passages (311 words) ===")
    track_a = []
    g_tot = Counter(); w_tot = Counter(); total_words = 0
    for label, rec, s, a, b in PASSAGES:
        wav = EXISTING_WAV_DIR / f"{rec}_s{s:03d}_{a}_{b}.wav"
        t0 = time.perf_counter(); gw = golden_check(str(wav), s, a, b); g_dt = time.perf_counter() - t0
        gs = golden_summary(gw)
        t0 = time.perf_counter(); ws, rep, tr = whisper_eval(str(wav), s, a, b, transcriber); w_dt = time.perf_counter() - t0
        g_tot.update({k: gs["counts"].get(k, 0) for k in ["correct", "wrong", "harakat", "pending", "current"]})
        w_tot.update(ws["counts"])
        total_words += ws["words"]
        track_a.append({
            "label": label, "wav": str(wav), "surah": s, "first": a, "last": b, "words": ws["words"],
            "golden": gs, "golden_seconds": round(g_dt, 3),
            "golden_flagged": [w for w in gw if w["status"] != "correct"],
            "whisper": ws, "whisper_seconds": round(w_dt, 3),
        })
        print(f"  {label:<34} words={ws['words']:2d} | Golden wrong={gs['wrong']} harakat={gs['harakat']} {gs['harakat_reasons']} ({g_dt:.2f}s) | Whisper red={ws['red']} diac={ws['diacritic_possible']} score={ws['score']} ({w_dt:.2f}s)")
        for fw in [w for w in gw if w["status"] != "correct"]:
            print(f"      Golden {fw['status']}({fw['reason']}): {fw['expected']} <- {fw['heard']}")
        for fw in ws["flagged"]:
            print(f"      Whisper {fw['status']}: {fw['expected']} | act={fw['actual']} | conf={fw['conf']}")
    track_a_summary = {
        "total_words": total_words,
        "golden": {
            "counts": dict(g_tot),
            "red_false_alarms": g_tot.get("wrong", 0),
            "red_false_alarms_per_100_words": round(g_tot.get("wrong", 0) / total_words * 100, 2),
            "harakat_possible": g_tot.get("harakat", 0),
            "harakat_possible_per_100_words": round(g_tot.get("harakat", 0) / total_words * 100, 2),
            "pending_or_current": g_tot.get("pending", 0) + g_tot.get("current", 0),
        },
        "whisper": {
            "red_false_alarms": w_tot.get("missing", 0) + w_tot.get("extra", 0) + w_tot.get("substituted", 0),
            "red_false_alarms_per_100_words": round((w_tot.get("missing", 0) + w_tot.get("extra", 0) + w_tot.get("substituted", 0)) / total_words * 100, 2),
            "missing": w_tot.get("missing", 0), "extra": w_tot.get("extra", 0),
            "substituted": w_tot.get("substituted", 0), "uncertain": w_tot.get("uncertain", 0),
            "diacritic_possible": w_tot.get("diacritic_possible", 0),
            "diacritic_possible_per_100_words": round(w_tot.get("diacritic_possible", 0) / total_words * 100, 2),
        },
    }
    print(f"  TRACK A TOTAL: Golden red={track_a_summary['golden']['red_false_alarms']}/311 ({track_a_summary['golden']['red_false_alarms_per_100_words']}/100), harakat={track_a_summary['golden']['harakat_possible']}/311 ({track_a_summary['golden']['harakat_possible_per_100_words']}/100) | Whisper red={track_a_summary['whisper']['red_false_alarms']}/311 ({track_a_summary['whisper']['red_false_alarms_per_100_words']}/100), diac={track_a_summary['whisper']['diacritic_possible']}/311, uncertain={track_a_summary['whisper']['uncertain']}")
    report["track_a"] = {"summary": track_a_summary, "passages": track_a}

    # ---- Track B1 ----
    print("\n=== TRACK B1: 8 real-audio spliced deliberate mistakes ===")
    b1 = []
    g_det = 0; w_det = 0
    for i, (label, s, first, last, err_type, target_ayahs) in enumerate(B1_CASES):
        wav = EXISTING_WAV_DIR / f"mistake_{i}.wav"
        gw = golden_check(str(wav), s, first, last)
        gs = golden_summary(gw)
        ws, rep, tr = whisper_eval(str(wav), s, first, last, transcriber)
        whisper_min = {0: 2, 1: 2, 2: 3, 3: 5, 4: 2, 5: 2, 6: 2, 7: 1}[i]
        w_ok = ws["counts"].get(err_type, 0) >= whisper_min
        if w_ok:
            w_det += 1
        target_wrong = [w for w in gw if w["ayah"] in target_ayahs and w["status"] == "wrong"]
        if err_type in ("missing", "substituted"):
            g_ok = len(target_wrong) > 0
        else:
            # Golden has no "extra" verdict; repeated audio is either ignored or makes expected words wrong.
            g_ok = False
        if g_ok:
            g_det += 1
        b1.append({
            "index": i, "label": label, "wav": str(wav), "surah": s, "first": first, "last": last,
            "expected_type": err_type, "target_ayahs": target_ayahs,
            "golden": gs, "golden_target_wrong": len(target_wrong),
            "golden_flagged": [w for w in gw if w["status"] != "correct"],
            "golden_detected": g_ok,
            "whisper": ws, "whisper_min_expected": whisper_min, "whisper_detected": w_ok,
        })
        print(f"  [{i}] {label:<60} Golden={'DETECTED' if g_ok else 'MISSED'} wrong={gs['wrong']} pending/current={gs['pending_or_current']} | Whisper={'DETECTED' if w_ok else 'MISSED'} {err_type}={ws['counts'].get(err_type,0)}")
    report["track_b1"] = {
        "total": len(B1_CASES),
        "golden_detected": g_det,
        "golden_missing_substituted_detected": sum(1 for x in b1 if x["expected_type"] != "extra" and x["golden_detected"]),
        "golden_missing_substituted_total": sum(1 for x in b1 if x["expected_type"] != "extra"),
        "golden_extra_detected": sum(1 for x in b1 if x["expected_type"] == "extra" and x["golden_detected"]),
        "golden_extra_total": sum(1 for x in b1 if x["expected_type"] == "extra"),
        "whisper_detected": w_det, "cases": b1,
    }
    print(f"  TRACK B1 TOTAL: Golden {g_det}/{len(B1_CASES)} (missing/substituted {report['track_b1']['golden_missing_substituted_detected']}/{report['track_b1']['golden_missing_substituted_total']}, extra {report['track_b1']['golden_extra_detected']}/{report['track_b1']['golden_extra_total']}) | Whisper {w_det}/{len(B1_CASES)}")

    # ---- Track B2 ----
    print("\n=== TRACK B2: scripted mistakes (same input/text semantics) ===")
    slip_audio = str(EXISTING_WAV_DIR / "nas_1_3_for_slip.wav")
    scripted = run_scripted(transcriber, slip_audio)
    for c in scripted:
        gsum = c["golden"]["summary"] if "summary" in c["golden"] else c["golden"]
        wcounts = c["whisper"].get("counts", {})
        wslip = c["whisper"].get("similar_verse_slip")
        print(f"  {c['id']:<22} Golden counts={gsum.get('counts')} | Whisper counts={wcounts}" + (f" slip={bool(wslip)}" if "similar_verse_slip" in c["whisper"] else ""))
        if c["id"] in ("skipped_word", "substituted_word", "dallin_dad_to_za"):
            print(f"      Golden flagged: {[(w['expected'], w['status'], w['reason'], w['heard']) for w in c['golden'].get('words', []) if w['status'] != 'correct']}")
            print(f"      Whisper flagged: {c['whisper'].get('flagged')}")
        elif c["id"] in ("wrong_vowel", "dallin_short_madd"):
            print(f"      Golden flagged: {[(w['expected'], w['status'], w['reason'], w['heard']) for w in c['golden'].get('words', []) if w['status'] != 'correct']}")
            print(f"      Whisper flagged: {c['whisper'].get('flagged')}")
        elif c["id"] in ("repetition", "self_correction"):
            print(f"      Golden flagged: {[(w['expected'], w['status'], w['reason']) for w in c['golden'].get('words', []) if w['status'] != 'correct']}")
            print(f"      Whisper live: alerts={[o['should_alert'] for o in c['whisper'].get('chunk_outputs', [])]} counts={wcounts} score={c['whisper'].get('score')}")
        elif c["id"] == "similar_verse_slip":
            print(f"      Golden: wrong={gsum.get('wrong')} pending/current={gsum.get('pending_or_current')} complete={gsum.get('all_complete')}")
            print(f"      Whisper: slip={wslip.get('matched', {}).get('surah') if wslip else None} counts={wcounts}")
    report["track_b2"] = scripted

    # ---- Track D: robustness variants ----
    print("\n=== TRACK D: continuous / fast / mid-ayah pause / background noise variants ===")
    track_d = []
    for v in variants:
        wav = v["wav"]
        t0 = time.perf_counter(); gw = golden_check(wav, v["surah"], v["first"], v["last"]); g_dt = time.perf_counter() - t0
        gs = golden_summary(gw)
        t0 = time.perf_counter(); ws, rep, tr = whisper_eval(wav, v["surah"], v["first"], v["last"], transcriber); w_dt = time.perf_counter() - t0
        entry = dict(v)
        entry.update({
            "golden": gs, "golden_seconds": round(g_dt, 3),
            "golden_flagged": [w for w in gw if w["status"] != "correct"],
            "whisper": ws, "whisper_seconds": round(w_dt, 3),
        })
        track_d.append(entry)
        print(f"  [{v['category']:<17}] {v['label']:<72} Golden wrong={gs['wrong']} harakat={gs['harakat']} pend/curr={gs['pending_or_current']} ({g_dt:.2f}s) | Whisper red={ws['red']} diac={ws['diacritic_possible']} score={ws['score']} ({w_dt:.2f}s)")
        for fw in [w for w in gw if w["status"] != "correct"]:
            print(f"      Golden {fw['status']}({fw['reason']}): {fw['expected']} <- {fw['heard']}")
        for fw in ws["flagged"]:
            print(f"      Whisper {fw['status']}: {fw['expected']} | act={fw['actual']} | conf={fw['conf']}")
    report["track_d"] = track_d

    # ---- live latency ----
    if not args.skip_live:
        print("\n=== LIVE LATENCY ===")
        g_live = measure_golden_streaming()
        w_live = measure_whisper_live()
        report["live_latency"] = {"golden": g_live, "whisper": w_live}
        print(f"  Golden: 100ms chunks compute mean={g_live['chunk_ms_mean']}ms p50={g_live['chunk_ms_p50']}ms p95={g_live['chunk_ms_p95']}ms max={g_live['chunk_ms_max']}ms RTF={g_live['rtf']}")
        for row in g_live["ayah_lags"]:
            print(f"      ayah 1:{row['ayah']} speech={row['speech_seconds']}s -> last mark {row['mark_time_after_speech_end_s']}s after speech end, done {row['done_after_speech_end_s']}s (words={row['word_count']}, complete={row['all_words_marked']})")
        cf = g_live["continuous_fatiha"]
        print(f"      continuous 1:1-7: done={cf['done']} words={cf['words']} last-mark={cf['last_mark_after_speech_end_s']}s after speech end, flags={cf['flagged']}")
        print(f"  Whisper live API chunks: {w_live['summary']}")

    # ---- resources ----
    if not args.skip_resources:
        print("\n=== CPU / RAM (subprocess /usr/bin/time -v, 12 passages) ===")
        g_res = run_time_v("golden")
        w_res = run_time_v("whisper")
        report["resources"] = {"golden": g_res, "whisper": w_res}
        for name, r in [("Golden", g_res), ("Whisper", w_res)]:
            w = r["worker"]
            print(f"  {name:<7} peak_rss={r['peak_rss_mb']}MB user_cpu={r['user_cpu_s']}s sys={r['sys_cpu_s']}s load={w.get('load_s')}s run_total={w.get('run_s')}s")

    # ---- systematic substitution probe ----
    print("\n=== SOUND SUBSTITUTION PROBE (Al-Fatiha 1:7, single-letter swaps in hear()) ===")
    probe = run_substitution_probe()
    report["sound_substitution_probe"] = probe
    print(f"  {probe['target_flagged']}/{probe['total_substitutions']} flagged ({100.0 - probe['forgiven_percent']:.1f}%), {probe['forgiven']} forgiven ({probe['forgiven_percent']}%)")
    print(f"  forgiven near-twin examples: {probe['forgiven_near_twin_pairs'][:12]}")
    print(f"  most common forgiven pairs: {probe['most_common_forgiven_pairs']}")

    # ---- size ----
    print("\n=== SIZE ===")
    sizes = size_report()
    report["size"] = sizes
    for k, v in sizes["apk_components"].items():
        print(f"  APK {k:<22} uncompressed={v['uncompressed']/1e6:7.2f}MB compressed={v['compressed']/1e6:7.2f}MB")
    for k, v in sizes["golden_components"].items():
        print(f"  Golden {k:<30} raw={v['uncompressed']/1e6:6.2f}MB zlib={v['zlib']/1e6:6.2f}MB")

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
