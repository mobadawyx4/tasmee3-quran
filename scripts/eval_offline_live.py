#!/usr/bin/env python3
"""Offline-only live-tasmee benchmark for the Golden Quran Tasmee Engine.

Runs WAV fixtures through the same 0.8 s streaming chunks used by the app and reports:
- red false alarms per 100 expected words (clean recitation),
- deliberate-mistake detection (8 spliced real-audio cases),
- cascade length (longest contiguous red run) and words to resync,
- local chunk latency.

All processing is local; nothing is uploaded and no API key is used.

Usage:
    .venv/bin/python scripts/eval_offline_live.py
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tasmee3.asr import QuranTranscriber  # noqa: E402
from tasmee3.engine.live import LiveRecitationSession  # noqa: E402
from tasmee3.engine.similar_verse import get_similar_verse_index  # noqa: E402
from tasmee3.quran_text import load_quran_corpus  # noqa: E402

SR = 16_000
WAV_DIR = PROJECT_ROOT / "tmp_eval" / "eval_wav"
VARIANT_DIR = PROJECT_ROOT / "tmp_eval" / "golden_eval" / "wav"
DEFAULT_OUT = PROJECT_ROOT / "docs" / "eval" / "offline-live.json"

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
    args = parser.parse_args()

    corpus = load_quran_corpus()
    result: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": {
            "mode": "normal",
            "chunk_seconds": 0.8,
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

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved {_rel(args.output)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
