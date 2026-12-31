#!/usr/bin/env python3
"""Offline (Golden Quran) vs online (Groq free Whisper) live-tasmee benchmark.

Runs the *same* WAV fixtures through both live pipelines and reports:
- red false alarms per 100 expected words (clean recitation),
- deliberate-mistake detection (8 spliced real-audio cases),
- cascade length (longest contiguous red run) and words to resync,
- request/chunk latency (offline compute ms vs online network+ASR ms).

Online mode needs a free Groq API key in the environment (``GROQ_API_KEY``) and
never prints/stores the key. Without the key, the script still measures the offline
engine and writes an explicit ``online_status: blocked`` section instead of inventing
numbers. The same audio windows and correction/report rules are used for both modes.

Usage:
    .venv/bin/python scripts/eval_online_vs_offline.py
    GROQ_API_KEY=gsk_... .venv/bin/python scripts/eval_online_vs_offline.py
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
import wave
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tasmee3.asr import QuranTranscriber, TranscribedWord  # noqa: E402
from tasmee3.engine.live import LiveRecitationSession  # noqa: E402
from tasmee3.engine.similar_verse import get_similar_verse_index  # noqa: E402
from tasmee3.quran_text import load_quran_corpus  # noqa: E402

SR = 16_000
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3"
WAV_DIR = PROJECT_ROOT / "tmp_eval" / "eval_wav"
VARIANT_DIR = PROJECT_ROOT / "tmp_eval" / "golden_eval" / "wav"
DEFAULT_OUT = PROJECT_ROOT / "docs" / "eval" / "online-vs-offline.json"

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
    ("Repeated Ayah 2 in Al-Ikhlas 112:1-4 (repetition/extra)", 112, 1, 4, "extra", []),
    ("Repeated Ayah 3 in Al-Fatiha 1:1-4 (repetition/extra)", 1, 1, 4, "extra", []),
    ("Substituted Ayah 2 (Falaq 113:2 spliced into Ikhlas 112:1-4)", 112, 1, 4, "substituted", [2]),
    ("Substituted Ayah 2 (Nas 114:3 spliced into Nas 114:1-3)", 114, 1, 3, "substituted", [2]),
]

VARIANTS = [
    ("Continuous Fatiha 1:1-7 (Husary)", "continuous_fatiha_husary_1_7.wav", 1, 1, 7, "pause"),
    ("Continuous An-Nas 114:1-6 (Alafasy)", "continuous_nas_alafasy_1_6.wav", 114, 1, 6, "pause"),
    ("Fast 1.35x Fatiha 1:1-7 (Husary)", "fast135_fatiha_husary_1_7.wav", 1, 1, 7, "ordinary_voice"),
    ("Fast 1.35x An-Nas 114:1-6 (Alafasy)", "fast135_nas_alafasy_1_6.wav", 114, 1, 6, "ordinary_voice"),
    ("Mid-ayah 1.2s pause Fatiha 1:1-7 (Husary)", "midpause_fatiha_husary_1_7.wav", 1, 1, 7, "pause"),
    ("Mid-ayah 1.2s pause Kawthar 108:1-3 (Husary)", "midpause_kawthar_husary_1_3.wav", 108, 1, 3, "pause"),
    ("White noise 20dB Fatiha 1:1-7 (Husary)", "noise_white_20db_fatiha_husary_1_7.wav", 1, 1, 7, "ordinary_voice"),
    ("Pink noise 15dB An-Nas 114:1-6 (Alafasy)", "noise_pink_15db_nas_alafasy_1_6.wav", 114, 1, 6, "ordinary_voice"),
    ("White noise 10dB Ikhlas 112:1-4 (Alafasy)", "noise_white_10db_ikhlas_alafasy_1_4.wav", 112, 1, 4, "ordinary_voice"),
]

SLIP_FIXTURE = ("Similar-verse slip: expected Al-Falaq 113:1-3, audio An-Nas 114:1-3", "nas_1_3_for_slip.wav", 113, 1, 3)


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def load_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        if w.getframerate() != SR or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError(f"Expected 16 kHz mono PCM16 WAV: {path}")
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def encode_wav(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    data = np.clip(samples, -1.0, 1.0)
    pcm = np.round(data * 32767.0).astype(np.int16)
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def _report_metrics(report_dict: dict[str, Any], expected_words: int) -> dict[str, Any]:
    words = report_dict.get("words") or []
    red_statuses = {"missing", "substituted", "extra"}
    reds = [w for w in words if w.get("status") in red_statuses]
    # Cascade = longest contiguous run of red words in report order.
    max_run = 0
    run = 0
    for w in words:
        if w.get("status") in red_statuses:
            run += 1
            max_run = max(max_run, run)
        else:
            run = 0
    # Words to resync = distance from first red word to first correct word after its red run.
    resync = 0
    first_red = next((i for i, w in enumerate(words) if w.get("status") in red_statuses), None)
    if first_red is not None:
        j = first_red
        while j < len(words) and words[j].get("status") in red_statuses:
            j += 1
        while j < len(words) and words[j].get("status") != "correct":
            j += 1
        if j < len(words):
            resync = j - first_red
    return {
        "expected_words": expected_words,
        "red_false_alarms": len(reds),
        "red_false_alarms_per_100_words": round(len(reds) / max(1, expected_words) * 100.0, 2),
        "amber_uncertain": sum(1 for w in words if w.get("status") == "uncertain"),
        "diacritic_possible": sum(1 for w in words if w.get("status") == "diacritic_possible"),
        "cascade_length": max_run,
        "words_to_resync": resync,
        "score": report_dict.get("score"),
        "counts": report_dict.get("counts", {}),
    }


def _detect_slip(corpus: Any, ayat: list, report_dict: dict[str, Any]) -> Optional[dict[str, Any]]:
    counts = report_dict.get("counts", {})
    err_cnt = counts.get("missing", 0) + counts.get("substituted", 0) + counts.get("extra", 0)
    idx = get_similar_verse_index(corpus)
    return idx.detect_slip(
        expected_ayat=ayat,
        transcribed_text=report_dict.get("transcribed_text", ""),
        report_score=float(report_dict.get("score", 0.0)),
        word_error_count=int(err_cnt),
    )


# ---------- Offline Golden live pipeline (mirrors app.js 0.8 s streaming chunks) ----------

class OfflineRunner:
    def __init__(self, corpus: Any):
        self.corpus = corpus
        self.transcriber = QuranTranscriber()
        self.transcriber.warm_up()

    def close(self) -> None:
        self.transcriber.close()

    def run(self, wav: Path, surah: int, first: int, last: int) -> dict[str, Any]:
        audio = load_wav(wav)
        ayat = self.corpus.get_ayat(surah, first, last)
        sess = LiveRecitationSession(
            session_id=f"offline-{uuid.uuid4().hex[:8]}",
            ayat=ayat,
            surah_name_ar=f"S{surah}",
            mode="normal",
        )
        gs = self.transcriber.create_golden_session(ayat, mode="normal")
        sess.attach_golden_session(gs)
        chunk_n = int(0.8 * SR)
        lat_ms: list[float] = []
        t_all = time.perf_counter()
        for off in range(0, len(audio), chunk_n):
            piece = audio[off : off + chunk_n]
            t0 = time.perf_counter()
            sess.process_golden_audio_chunk(piece, overlap_seconds=0.0, latency_ms=0.0)
            lat_ms.append((time.perf_counter() - t0) * 1000.0)
        t_fin = time.perf_counter()
        report, _alerts = sess.finish_golden_session(similar_index=get_similar_verse_index(self.corpus))
        finish_ms = (time.perf_counter() - t_fin) * 1000.0
        total_ms = (time.perf_counter() - t_all) * 1000.0
        rd = report.to_dict()
        slip = rd.get("similar_verse_slip")
        if slip is None:
            slip = _detect_slip(self.corpus, ayat, rd)
        return {
            "report": rd,
            "similar_verse_slip": slip,
            "latency_ms": _latency_stats(lat_ms, finish_ms=finish_ms, total_ms=total_ms),
            "audio_seconds": round(len(audio) / SR, 2),
        }


def _latency_stats(vals: list[float], *, finish_ms: float = 0.0, total_ms: float = 0.0) -> dict[str, Any]:
    if not vals:
        return {"requests": 0, "mean_ms": None, "p95_ms": None, "max_ms": None,
                "finish_ms": round(finish_ms, 2), "total_ms": round(total_ms, 2)}
    arr = np.array(vals, dtype=np.float64)
    return {
        "requests": len(vals),
        "mean_ms": round(float(arr.mean()), 2),
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "max_ms": round(float(arr.max()), 2),
        "finish_ms": round(finish_ms, 2),
        "total_ms": round(total_ms, 2),
    }


# ---------- Online Groq live pipeline (mirrors app.js rolling/silence-gated windows) ----------

def groq_segment_confidence(seg: dict[str, Any]) -> float:
    lp = seg.get("avg_logprob")
    conf = math.exp(max(-5.0, min(0.0, float(lp)))) if isinstance(lp, (int, float)) else 0.85
    nsp = seg.get("no_speech_prob")
    if isinstance(nsp, (int, float)) and nsp > 0:
        conf *= max(0.2, 1.0 - min(1.0, float(nsp)))
    return max(0.0, min(1.0, conf))


def find_segment(segments: list[dict[str, Any]], start: Optional[float]) -> Optional[dict[str, Any]]:
    if not segments:
        return None
    if start is None or not isinstance(start, (int, float)):
        return segments[0]
    for seg in segments:
        a, b = seg.get("start"), seg.get("end")
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a - 0.08 <= start <= b + 0.08:
            return seg
    return segments[0]


def parse_groq_words(data: dict[str, Any]) -> list[dict[str, Any]]:
    segments = [s for s in (data.get("segments") or []) if isinstance(s, dict)]
    raw_words = data.get("words") if isinstance(data.get("words"), list) else []
    out: list[dict[str, Any]] = []
    if raw_words:
        for w in raw_words:
            if not isinstance(w, dict):
                continue
            text = str(w.get("word", w.get("text", "")) or "").strip()
            if not text:
                continue
            seg = find_segment(segments, w.get("start"))
            conf = w.get("confidence", w.get("probability"))
            if not isinstance(conf, (int, float)):
                conf = groq_segment_confidence(seg) if seg else 0.85
            conf = max(0.0, min(1.0, float(conf)))
            out.append({
                "text": text,
                "confidence": conf,
                "min_token_prob": conf,
                "token_count": max(1, len(text.split())),
                "start": w.get("start"),
            })
        if out:
            return out
    for seg in segments:
        text = str(seg.get("text", "") or "").strip()
        if not text:
            continue
        conf = groq_segment_confidence(seg)
        out.append({
            "text": text,
            "confidence": conf,
            "min_token_prob": conf,
            "token_count": max(1, len(text.split())),
            "start": seg.get("start"),
            "end": seg.get("end"),
        })
    if out:
        return out
    text = str(data.get("text", "") or "").strip()
    if text:
        return [{"text": text, "confidence": 0.8, "min_token_prob": 0.8,
                 "token_count": max(1, len(text.split())), "start": None}]
    return []


_GROQ_REQUEST_TIMES: deque[float] = deque()
GROQ_MAX_RPM = max(1, int(float(os.environ.get("GROQ_MAX_RPM", "9"))))


def _pace_groq_request() -> None:
    """Keep this benchmark below Groq's free-tier 10 RPM limit (default 9 RPM)."""
    while True:
        now = time.monotonic()
        while _GROQ_REQUEST_TIMES and now - _GROQ_REQUEST_TIMES[0] >= 60.5:
            _GROQ_REQUEST_TIMES.popleft()
        if len(_GROQ_REQUEST_TIMES) < GROQ_MAX_RPM:
            _GROQ_REQUEST_TIMES.append(now)
            return
        wait = 60.5 - (now - _GROQ_REQUEST_TIMES[0])
        if wait > 0:
            time.sleep(min(wait, 5.0))


def transcribe_groq(wav_bytes: bytes, api_key: str, timeout: float = 35.0) -> tuple[dict[str, Any], float]:
    boundary = f"----tasmee3{uuid.uuid4().hex}"
    fields = {
        "model": GROQ_MODEL,
        "language": "ar",
        "response_format": "verbose_json",
        "temperature": "0",
    }
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        )
    for granularity in ("word", "segment"):
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"timestamp_granularities[]\"\r\n\r\n{granularity}\r\n".encode()
        )
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"window.wav\"\r\n"
        "Content-Type: audio/wav\r\n\r\n".encode() + wav_bytes + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)

    last_err: Optional[Exception] = None
    for attempt in range(3):
        _pace_groq_request()
        req = urllib.request.Request(
            GROQ_URL,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "Tasmee3-Benchmark/1.0",
                "Accept": "application/json",
            },
        )
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            return payload, (time.perf_counter() - t0) * 1000.0
        except urllib.error.HTTPError as err:
            last_err = err
            retry_after = err.headers.get("retry-after") if err.headers else None
            wait = 60.0
            if retry_after:
                try:
                    wait = max(1.0, float(retry_after))
                except ValueError:
                    pass
            if err.code == 429 and attempt < 2 and wait <= 90:
                print(f"  [rate-limit] HTTP 429; waiting {wait:.0f}s before retry {attempt + 2}/3")
                time.sleep(wait + 0.5)
                continue
            if 500 <= err.code < 600 and attempt < 2:
                print(f"  [transient] HTTP {err.code}; retrying in 2s ({attempt + 2}/3)")
                time.sleep(2.0)
                continue
            break
        except urllib.error.URLError as err:
            last_err = err
            if attempt < 2:
                print(f"  [network] {err.reason}; retrying in 2s ({attempt + 2}/3)")
                time.sleep(2.0)
                continue
            break
    if isinstance(last_err, urllib.error.HTTPError):
        try:
            detail = last_err.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            detail = ""
        raise RuntimeError(f"Groq request failed with HTTP {last_err.code}: {detail}") from last_err
    raise RuntimeError(f"Groq request failed: {last_err}") from last_err


def plan_online_windows(audio: np.ndarray) -> list[tuple[int, int]]:
    """Split audio into silence-gated <=15 s windows with 1.5 s overlap on forced cuts."""
    frame = int(0.1 * SR)
    max_n = int(15.0 * SR)
    min_n = int(2.5 * SR)
    silence_gate_n = int(1.1 * SR)
    overlap_n = int(1.5 * SR)
    frames = [audio[i : i + frame] for i in range(0, len(audio), frame)] or [audio]
    rms = [float(np.sqrt(np.mean(f.astype(np.float64) ** 2))) if len(f) else 0.0 for f in frames]
    peak = max(rms) if rms else 0.0
    silent_th = 0.012
    windows: list[tuple[int, int]] = []
    start = 0
    silence_run = 0
    i = 0
    while i < len(frames):
        fi_end = min(len(audio), (i + 1) * frame)
        win_len = fi_end - start
        if rms[i] < silent_th:
            silence_run += len(frames[i])
        else:
            silence_run = 0
        cut = False
        if win_len >= min_n and silence_run >= silence_gate_n:
            cut = True
            end = fi_end
        elif win_len >= max_n:
            cut = True
            end = fi_end
        if cut and peak >= silent_th:
            windows.append((start, end))
            # forced-cut or after speech? use overlap only when no long trailing silence
            if silence_run >= silence_gate_n:
                start = end  # complete window ended on silence; no overlap needed
                silence_run = 0
            else:
                start = max(start, end - overlap_n)
        i += 1
    if start < len(audio):
        tail_peak = float(np.max(np.abs(audio[start : start + int(0.2 * SR)]))) if start < len(audio) else 0.0
        if tail_peak >= silent_th:
            windows.append((start, len(audio)))
    return windows


class OnlineRunner:
    def __init__(self, corpus: Any, api_key: str):
        self.corpus = corpus
        self.api_key = api_key

    def run(self, wav: Path, surah: int, first: int, last: int) -> dict[str, Any]:
        audio = load_wav(wav)
        ayat = self.corpus.get_ayat(surah, first, last)
        sess = LiveRecitationSession(
            session_id=f"online-{uuid.uuid4().hex[:8]}",
            ayat=ayat,
            surah_name_ar=f"S{surah}",
            mode="normal",
        )
        sess.online_mode = True
        sess.external_words_ingested = True
        windows = plan_online_windows(audio)
        lat_ms: list[float] = []
        audio_sent_sec = 0.0
        t_all = time.perf_counter()
        prev_end = 0
        for w_start, w_end in windows:
            piece = audio[w_start:w_end]
            wav_bytes = encode_wav(piece)
            data, req_ms = transcribe_groq(wav_bytes, self.api_key)
            lat_ms.append(req_ms)
            audio_sent_sec += len(piece) / SR
            parsed = parse_groq_words(data)
            # On forced overlap windows, drop words whose timestamps fall inside the overlap.
            overlap_trim = (prev_end - w_start) / SR if prev_end > w_start else 0.0
            prev_end = w_end
            kept: list[TranscribedWord] = []
            for item in parsed:
                st = item.get("start")
                if overlap_trim > 0.05 and isinstance(st, (int, float)) and st < overlap_trim - 0.05:
                    continue
                kept.append(
                    TranscribedWord(
                        text=item["text"],
                        confidence=item["confidence"],
                        min_token_prob=item["min_token_prob"],
                        token_count=item["token_count"],
                    )
                )
            sess.process_chunk_words(
                kept,
                duration_seconds=len(piece) / SR,
                latency_ms=req_ms,
                ends_mid_speech=False,
            )
        t_fin = time.perf_counter()
        sess.collect_final_missing_alerts()
        report = sess.finalize_report()
        finish_ms = (time.perf_counter() - t_fin) * 1000.0
        total_ms = (time.perf_counter() - t_all) * 1000.0
        rd = report.to_dict()
        slip = _detect_slip(self.corpus, ayat, rd)
        return {
            "report": rd,
            "similar_verse_slip": slip,
            "latency_ms": _latency_stats(lat_ms, finish_ms=finish_ms, total_ms=total_ms),
            "audio_seconds": round(len(audio) / SR, 2),
            "audio_sent_seconds": round(audio_sent_sec, 2),
            "windows": len(windows),
        }


# ---------- Benchmark tracks ----------

def run_suite(runner: Any, corpus: Any) -> dict[str, Any]:
    clean = []
    total_words = 0
    for label, rec, s, a, b in PASSAGES:
        wav = WAV_DIR / f"{rec}_s{s:03d}_{a}_{b}.wav"
        if not wav.exists():
            raise FileNotFoundError(wav)
        res = runner.run(wav, s, a, b)
        m = _report_metrics(res["report"], res["report"]["total_expected_words"])
        total_words += res["report"]["total_expected_words"]
        clean.append({"label": label, "wav": _rel(wav), **m, "latency_ms": res["latency_ms"]})
    clean_red = sum(x["red_false_alarms"] for x in clean)
    clean_summary = {
        "passages": len(clean),
        "total_words": total_words,
        "red_false_alarms": clean_red,
        "red_false_alarms_per_100_words": round(clean_red / max(1, total_words) * 100.0, 2),
        "amber_uncertain": sum(x["amber_uncertain"] for x in clean),
        "diacritic_possible": sum(x["diacritic_possible"] for x in clean),
        "max_cascade_length": max((x["cascade_length"] for x in clean), default=0),
        "mean_score": round(sum(float(x["score"] or 0) for x in clean) / max(1, len(clean)), 2),
    }

    b1 = []
    detected = 0
    for i, (label, s, a, b, expected_type, target_ayahs) in enumerate(B1_CASES):
        wav = WAV_DIR / f"mistake_{i}.wav"
        res = runner.run(wav, s, a, b)
        rd = res["report"]
        words = rd.get("words", [])
        counts = rd.get("counts", {})
        if expected_type == "extra":
            ok = counts.get("extra", 0) >= 1
        else:
            # Spliced missing/substituted audio can surface as either missing or
            # substituted depending on ASR; any red finding in the target ayah counts.
            ok = any(
                w.get("ayah") in target_ayahs
                and w.get("status") in ("missing", "substituted")
                for w in words
            )
        if ok:
            detected += 1
        m = _report_metrics(rd, rd["total_expected_words"])
        b1.append({
            "index": i,
            "label": label,
            "wav": _rel(wav),
            "expected_type": expected_type,
            "target_ayahs": target_ayahs,
            "detected": ok,
            "max_cascade_length": m["cascade_length"],
            "words_to_resync": m["words_to_resync"],
            "latency_ms": res["latency_ms"],
        })
    b1_summary = {
        "cases": len(b1),
        "detected": detected,
        "missing_substituted_detected": sum(
            1 for x in b1 if x["expected_type"] != "extra" and x["detected"]
        ),
        "missing_substituted_total": sum(1 for x in b1 if x["expected_type"] != "extra"),
        "extra_detected": sum(1 for x in b1 if x["expected_type"] == "extra" and x["detected"]),
        "extra_total": sum(1 for x in b1 if x["expected_type"] == "extra"),
        "mean_cascade_length": round(sum(x["max_cascade_length"] for x in b1) / max(1, len(b1)), 2),
        "mean_words_to_resync": round(sum(x["words_to_resync"] for x in b1) / max(1, len(b1)), 2),
    }

    variants = []
    var_words = 0
    for label, fname, s, a, b, category in VARIANTS:
        wav = VARIANT_DIR / fname
        if not wav.exists():
            continue
        res = runner.run(wav, s, a, b)
        m = _report_metrics(res["report"], res["report"]["total_expected_words"])
        var_words += res["report"]["total_expected_words"]
        variants.append({"label": label, "wav": _rel(wav), "category": category, **m, "latency_ms": res["latency_ms"]})
    var_red = sum(x["red_false_alarms"] for x in variants)
    variants_summary = {
        "cases": len(variants),
        "total_words": var_words,
        "red_false_alarms": var_red,
        "red_false_alarms_per_100_words": round(var_red / max(1, var_words) * 100.0, 2),
        "max_cascade_length": max((x["cascade_length"] for x in variants), default=0),
    }

    label, fname, s, a, b = SLIP_FIXTURE
    slip_wav = WAV_DIR / fname
    slip_res = runner.run(slip_wav, s, a, b) if slip_wav.exists() else None
    slip_summary = None
    if slip_res is not None:
        rd = slip_res["report"]
        slip_summary = {
            "label": label,
            "wav": _rel(slip_wav),
            **_report_metrics(rd, rd["total_expected_words"]),
            "similar_verse_slip_detected": bool(slip_res.get("similar_verse_slip")),
            "similar_verse_slip": slip_res.get("similar_verse_slip"),
        }

    all_latencies = [
        entry["latency_ms"]
        for group in (clean, b1, variants)
        for entry in group
        if entry.get("latency_ms") and entry["latency_ms"].get("requests")
    ]
    overall_latency = {
        "requests": sum(x["requests"] for x in all_latencies),
        "mean_ms": round(
            sum(float(x["mean_ms"]) * x["requests"] for x in all_latencies)
            / max(1, sum(x["requests"] for x in all_latencies)),
            2,
        ),
        "max_p95_ms": max((float(x["p95_ms"]) for x in all_latencies), default=None),
    }

    return {
        "track_a_clean": {"summary": clean_summary, "passages": clean},
        "track_b1_deliberate_mistakes": {"summary": b1_summary, "cases": b1},
        "track_d_robustness": {"summary": variants_summary, "variants": variants},
        "similar_verse_slip": slip_summary,
        "latency": overall_latency,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--offline-only", action="store_true")
    parser.add_argument("--require-online", action="store_true",
                        help="Exit non-zero if GROQ_API_KEY is missing")
    args = parser.parse_args()

    corpus = load_quran_corpus()
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    result: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": {
            "mode": "normal",
            "offline_chunk_seconds": 0.8,
            "online_window_min_seconds": 2.5,
            "online_window_max_seconds": 15.0,
            "online_silence_gate_seconds": 1.1,
            "online_overlap_seconds": 1.5,
            "online_model": GROQ_MODEL,
            "cascade_definition": "longest contiguous run of red (missing/substituted/extra) words in report order",
            "resync_definition": "positions from first red word to first correct word after the red run",
        },
        "fixture_caveat": (
            "Fixtures are EveryAyah professional recitations plus deterministic spliced/synthetic "
            "mistakes, fast-pace, pause and noise variants; real ordinary-phone voices are still "
            "needed and none are bundled."
        ),
    }

    print("=== OFFLINE: Golden Quran Tasmee Engine (streaming 0.8 s chunks) ===")
    offline_runner = OfflineRunner(corpus)
    try:
        offline_suite = run_suite(offline_runner, corpus)
    finally:
        offline_runner.close()
    result["offline"] = offline_suite
    oa = offline_suite["track_a_clean"]["summary"]
    ob = offline_suite["track_b1_deliberate_mistakes"]["summary"]
    od = offline_suite["track_d_robustness"]["summary"]
    print(f"  Track A clean: red {oa['red_false_alarms']}/{oa['total_words']} "
          f"({oa['red_false_alarms_per_100_words']}/100), score {oa['mean_score']}")
    print(f"  Track B1 mistakes: detected {ob['detected']}/{ob['cases']} "
          f"(missing/substituted {ob['missing_substituted_detected']}/{ob['missing_substituted_total']}, "
          f"extra {ob['extra_detected']}/{ob['extra_total']}), "
          f"cascade {ob['mean_cascade_length']}, resync {ob['mean_words_to_resync']}")
    print(f"  Track D robustness: red {od['red_false_alarms']}/{od['total_words']} "
          f"({od['red_false_alarms_per_100_words']}/100)")
    print(f"  Latency (local chunk mean): {offline_suite['latency']['mean_ms']} ms "
          f"(max p95 {offline_suite['latency']['max_p95_ms']} ms)")

    if args.offline_only or not api_key:
        reason = (
            "GROQ_API_KEY is not set; real online accuracy/latency cannot be measured without the "
            "user's free Groq key. No numbers were fabricated."
        )
        result["online"] = {"status": "blocked", "reason": reason}
        print("\n=== ONLINE: BLOCKED ===")
        print(f"  {reason}")
        if args.require_online:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            return 2
    else:
        print("\n=== ONLINE: Groq Whisper (free key from environment; key not stored) ===")
        online_runner = OnlineRunner(corpus, api_key)
        online_suite = run_suite(online_runner, corpus)
        result["online"] = {"status": "completed", **online_suite}
        na = online_suite["track_a_clean"]["summary"]
        nb = online_suite["track_b1_deliberate_mistakes"]["summary"]
        nd = online_suite["track_d_robustness"]["summary"]
        print(f"  Track A clean: red {na['red_false_alarms']}/{na['total_words']} "
              f"({na['red_false_alarms_per_100_words']}/100), score {na['mean_score']}")
        print(f"  Track B1 mistakes: detected {nb['detected']}/{nb['cases']} "
              f"(missing/substituted {nb['missing_substituted_detected']}/{nb['missing_substituted_total']}, "
              f"extra {nb['extra_detected']}/{nb['extra_total']}), "
              f"cascade {nb['mean_cascade_length']}, resync {nb['mean_words_to_resync']}")
        print(f"  Track D robustness: red {nd['red_false_alarms']}/{nd['total_words']} "
              f"({nd['red_false_alarms_per_100_words']}/100)")
        print(f"  Latency (online request mean): {online_suite['latency']['mean_ms']} ms "
              f"(max p95 {online_suite['latency']['max_p95_ms']} ms)")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved {_rel(args.output)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
