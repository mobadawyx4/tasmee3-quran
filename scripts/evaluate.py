#!/usr/bin/env python3
"""Gate 4 Honest Evaluation Suite for Tasmee3.

Track A: Correct-recitation false-alarm benchmark on professional reciter audio (EveryAyah).
Track B1: Audio-level deliberate mistakes (missing/extra/substituted ayat in real audio).
Track B2: Deterministic scripted deliberate-mistake suite (words + diacritics).

Outputs raw, unrounded-in-our-favor metrics to stdout and tmp_eval/eval_results.json.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tasmee3.asr import QuranTranscriber, TranscribedWord
from tasmee3.engine.compare import compare_recitation
from tasmee3.quran_text import get_quran_corpus

MP3_DIR = PROJECT_ROOT / "tmp_eval" / "eval_mp3"
WAV_DIR = PROJECT_ROOT / "tmp_eval" / "eval_wav"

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


def concat_mp3s_to_wav(mp3_paths: list[Path], out_wav: Path) -> Path:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if len(mp3_paths) == 1:
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(mp3_paths[0]),
            "-ar", "16000", "-ac", "1", str(out_wav),
        ]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for p in mp3_paths:
            cmd.extend(["-i", str(p)])
        inputs = "".join(f"[{i}:a]" for i in range(len(mp3_paths)))
        cmd.extend([
            "-filter_complex", f"{inputs}concat=n={len(mp3_paths)}:v=0:a=1[out]",
            "-map", "[out]", "-ar", "16000", "-ac", "1", str(out_wav),
        ])
    subprocess.run(cmd, check=True)
    return out_wav


def run_track_a(corpus, transcriber: QuranTranscriber) -> dict:
    print("=== TRACK A: Correct-Recitation False-Alarm Test (EveryAyah, Blind ASR) ===")
    totals = {
        "passages": 0,
        "expected_words": 0,
        "red_errors": 0,
        "missing": 0,
        "extra": 0,
        "substituted": 0,
        "uncertain": 0,
        "diacritic_normal": 0,
        "diacritic_strict": 0,
        "score_sum": 0.0,
    }
    details = []

    for label, reciter, surah, start_a, end_a in PASSAGES:
        mp3s = [MP3_DIR / f"{reciter}_{surah:03d}{a:03d}.mp3" for a in range(start_a, end_a + 1)]
        wav = concat_mp3s_to_wav(mp3s, WAV_DIR / f"{reciter}_s{surah:03d}_{start_a}_{end_a}.wav")
        ayat = corpus.get_ayat(surah, start_a, end_a)

        tr = transcriber.transcribe_file(wav)
        rep_norm = compare_recitation(ayat, list(tr.words), mode="normal")
        rep_strict = compare_recitation(ayat, list(tr.words), mode="strict")

        c = rep_norm.counts
        red = c["missing"] + c["extra"] + c["substituted"]
        totals["passages"] += 1
        totals["expected_words"] += rep_norm.total_expected_words
        totals["red_errors"] += red
        totals["missing"] += c["missing"]
        totals["extra"] += c["extra"]
        totals["substituted"] += c["substituted"]
        totals["uncertain"] += c["uncertain"]
        totals["diacritic_normal"] += c["diacritic_possible"]
        totals["diacritic_strict"] += rep_strict.counts["diacritic_possible"]
        totals["score_sum"] += rep_norm.score

        flagged_words = [
            {"status": w.status, "expected": w.expected, "actual": w.actual, "conf": w.confidence}
            for w in rep_norm.words
            if w.status != "correct"
        ]
        details.append({
            "label": label,
            "expected_words": rep_norm.total_expected_words,
            "score_normal": rep_norm.score,
            "score_strict": rep_strict.score,
            "counts_normal": c,
            "diacritic_strict": rep_strict.counts["diacritic_possible"],
            "flagged": flagged_words,
        })
        print(
            f"  {label:<32} words={rep_norm.total_expected_words:2d}  "
            f"score={rep_norm.score:5.1f}  red={red:2d} (M:{c['missing']} S:{c['substituted']} E:{c['extra']})  "
            f"unc={c['uncertain']}  diac(norm/strict)={c['diacritic_possible']}/{rep_strict.counts['diacritic_possible']}"
        )
        if flagged_words:
            for fw in flagged_words:
                print(f"      -> {fw['status']}: exp={fw['expected']} | act={fw['actual']} | conf={fw['conf']}")

    n_words = totals["expected_words"]
    summary = {
        "passages": totals["passages"],
        "total_expected_words": n_words,
        "red_false_alarms_total": totals["red_errors"],
        "red_false_alarms_per_100_words": round((totals["red_errors"] / n_words) * 100.0, 2) if n_words else 0.0,
        "missing_total": totals["missing"],
        "substituted_total": totals["substituted"],
        "extra_total": totals["extra"],
        "uncertain_total": totals["uncertain"],
        "uncertain_per_100_words": round((totals["uncertain"] / n_words) * 100.0, 2) if n_words else 0.0,
        "diacritic_possible_normal_total": totals["diacritic_normal"],
        "diacritic_possible_normal_per_100_words": round((totals["diacritic_normal"] / n_words) * 100.0, 2) if n_words else 0.0,
        "diacritic_possible_strict_total": totals["diacritic_strict"],
        "diacritic_possible_strict_per_100_words": round((totals["diacritic_strict"] / n_words) * 100.0, 2) if n_words else 0.0,
        "mean_score_normal": round(totals["score_sum"] / totals["passages"], 2),
        "passages_detail": details,
    }
    print(f"\nTRACK A SUMMARY ({n_words} total words across {totals['passages']} recitations):")
    print(f"  Red word false alarms:      {summary['red_false_alarms_total']} ({summary['red_false_alarms_per_100_words']:.2f} per 100 words)")
    print(f"  Yellow uncertain flags:     {summary['uncertain_total']} ({summary['uncertain_per_100_words']:.2f} per 100 words)")
    print(f"  Yellow diacritic (normal):  {summary['diacritic_possible_normal_total']} ({summary['diacritic_possible_normal_per_100_words']:.2f} per 100 words)")
    print(f"  Yellow diacritic (strict):  {summary['diacritic_possible_strict_total']} ({summary['diacritic_possible_strict_per_100_words']:.2f} per 100 words)")
    print(f"  Mean score (normal mode):   {summary['mean_score_normal']:.2f} / 100\n")
    return summary


def run_track_b1_audio_mistakes(corpus, transcriber: QuranTranscriber) -> dict:
    print("=== TRACK B1: Real Audio Deliberate-Mistake Detection (End-to-End Blind ASR) ===")
    cases = [
        # (name, surah, start, end, mp3_list, expected_error_type, min_expected_count)
        (
            "Missing Ayah 3 in Al-Fatiha 1:1-4",
            1, 1, 4,
            [MP3_DIR / "Husary_128kbps_001001.mp3", MP3_DIR / "Husary_128kbps_001002.mp3", MP3_DIR / "Husary_128kbps_001004.mp3"],
            "missing", 2,
        ),
        (
            "Missing Ayah 2 in Al-Ikhlas 112:1-4",
            112, 1, 4,
            [MP3_DIR / "Alafasy_128kbps_112001.mp3", MP3_DIR / "Alafasy_128kbps_112003.mp3", MP3_DIR / "Alafasy_128kbps_112004.mp3"],
            "missing", 2,
        ),
        (
            "Missing Ayah 2 in Al-Kawthar 108:1-3",
            108, 1, 3,
            [MP3_DIR / "Husary_128kbps_108001.mp3", MP3_DIR / "Husary_128kbps_108003.mp3"],
            "missing", 3,
        ),
        (
            "Missing Ayah 3 in Al-Kafirun 109:1-6 (similar ayat)",
            109, 1, 6,
            [
                MP3_DIR / "Alafasy_128kbps_109001.mp3",
                MP3_DIR / "Alafasy_128kbps_109002.mp3",
                MP3_DIR / "Alafasy_128kbps_109004.mp3",
                MP3_DIR / "Alafasy_128kbps_109005.mp3",
                MP3_DIR / "Alafasy_128kbps_109006.mp3",
            ],
            "missing", 5,
        ),
        (
            "Extra repeated Ayah 2 in Al-Ikhlas 112:1-4",
            112, 1, 4,
            [
                MP3_DIR / "Alafasy_128kbps_112001.mp3",
                MP3_DIR / "Alafasy_128kbps_112002.mp3",
                MP3_DIR / "Alafasy_128kbps_112002.mp3",
                MP3_DIR / "Alafasy_128kbps_112003.mp3",
                MP3_DIR / "Alafasy_128kbps_112004.mp3",
            ],
            "extra", 2,
        ),
        (
            "Extra repeated Ayah 3 in Al-Fatiha 1:1-4",
            1, 1, 4,
            [
                MP3_DIR / "Husary_128kbps_001001.mp3",
                MP3_DIR / "Husary_128kbps_001002.mp3",
                MP3_DIR / "Husary_128kbps_001003.mp3",
                MP3_DIR / "Husary_128kbps_001003.mp3",
                MP3_DIR / "Husary_128kbps_001004.mp3",
            ],
            "extra", 2,
        ),
        (
            "Substituted Ayah 2 (Falaq 113:2 spliced into Ikhlas 112:1-4)",
            112, 1, 4,
            [
                MP3_DIR / "Alafasy_128kbps_112001.mp3",
                MP3_DIR / "Husary_128kbps_113002.mp3",
                MP3_DIR / "Alafasy_128kbps_112003.mp3",
                MP3_DIR / "Alafasy_128kbps_112004.mp3",
            ],
            "substituted", 2,
        ),
        (
            "Substituted Ayah 2 (Nas 114:3 spliced into Nas 114:1-3)",
            114, 1, 3,
            [
                MP3_DIR / "Alafasy_128kbps_114001.mp3",
                MP3_DIR / "Alafasy_128kbps_114003.mp3",
                MP3_DIR / "Alafasy_128kbps_114003.mp3",
            ],
            "substituted", 1,
        ),
    ]

    detected = 0
    results = []
    for idx, (name, surah, s_a, e_a, mp3s, err_type, min_cnt) in enumerate(cases):
        wav = concat_mp3s_to_wav(mp3s, WAV_DIR / f"mistake_{idx}.wav")
        tr = transcriber.transcribe_file(wav)
        rep = compare_recitation(corpus.get_ayat(surah, s_a, e_a), list(tr.words), mode="normal")
        actual_cnt = rep.counts[err_type]
        passed = actual_cnt >= min_cnt
        if passed:
            detected += 1
        results.append({
            "case": name,
            "expected_type": err_type,
            "min_expected": min_cnt,
            "detected_count": actual_cnt,
            "counts": rep.counts,
            "score": rep.score,
            "passed": passed,
        })
        status = "DETECTED" if passed else "MISSED"
        print(f"  [{status}] {name:<58} {err_type}={actual_cnt} (min {min_cnt}) score={rep.score}")

    rate = round((detected / len(cases)) * 100.0, 1)
    print(f"\nTRACK B1 SUMMARY: {detected}/{len(cases)} audio-level deliberate mistakes detected ({rate}%)\n")
    return {"total": len(cases), "detected": detected, "detection_rate_pct": rate, "cases": results}


def run_track_b2_scripted_mistakes(corpus) -> dict:
    print("=== TRACK B2: Scripted Text Deliberate-Mistake Detection (20 Cases) ===")

    def _tw(txt: str) -> list[TranscribedWord]:
        return [TranscribedWord(w, 0.99, 0.99, 2) for w in txt.split()]

    scripted = [
        # Missing words (5)
        ("Missing word 1 (Al-Fatiha 1:2 drop رَبِّ)", 1, 2, 2, "الْحَمْدُ لِلَّهِ الْعَالَمِينَ", "missing", 1),
        ("Missing word 2 (Al-Ikhlas 112:4 drop كُفُوًا)", 112, 4, 4, "وَلَمْ يَكُنْ لَهُ أَحَدٌ", "missing", 1),
        ("Missing word 3 (Al-Kawthar 108:3 drop هُوَ)", 108, 3, 3, "إِنَّ شَانِئَكَ الْأَبْتَرُ", "missing", 1),
        ("Missing word 4 (An-Nas 114:1 drop بِرَبِّ)", 114, 1, 1, "قُلْ أَعُوذُ النَّاسِ", "missing", 1),
        ("Missing word 5 (Al-Asr 103:2 drop لَفِي)", 103, 2, 2, "إِنَّ الْإِنْسَانَ خُسْرٍ", "missing", 1),
        # Extra words (5)
        ("Extra word 1 (Al-Fatiha 1:4 insert كُلِّ)", 1, 4, 4, "مَالِكِ كُلِّ يَوْمِ الدِّينِ", "extra", 1),
        ("Extra word 2 (Al-Ikhlas 112:1 insert وَاحِدٌ)", 112, 1, 1, "قُلْ هُوَ اللَّهُ وَاحِدٌ أَحَدٌ", "extra", 1),
        ("Extra word 3 (Al-Kawthar 108:2 insert كَثِيرًا)", 108, 2, 2, "فَصَلِّ لِرَبِّكَ وَانْحَرْ كَثِيرًا", "extra", 1),
        ("Extra word 4 (An-Nas 114:2 insert كُلِّ)", 114, 2, 2, "مَلِكِ كُلِّ النَّاسِ", "extra", 1),
        ("Extra word 5 (Al-Falaq 113:1 insert رَبِّ)", 113, 1, 1, "قُلْ أَعُوذُ بِرَبِّ رَبِّ الْفَلَقِ", "extra", 1),
        # Substituted words (5)
        ("Substituted 1 (مَلِكِ for مَٰلِكِ in 1:4)", 1, 4, 4, "مَلِكِ يَوْمِ الدِّينِ", "substituted", 1),
        ("Substituted 2 (وَالْحَرْثَ for وَٱنْحَرْ in 108:2)", 108, 2, 2, "فَصَلِّ لِرَبِّكَ وَالْحَرْثَ", "substituted", 1),
        ("Substituted 3 (صَمَدٌ for أَحَدٌ in 112:1)", 112, 1, 1, "قُلْ هُوَ اللَّهُ صَمَدٌ", "substituted", 1),
        ("Substituted 4 (الْمُؤْمِنِينَ for الْعَالَمِينَ in 1:2)", 1, 2, 2, "الْحَمْدُ لِلَّهِ رَبِّ الْمُؤْمِنِينَ", "substituted", 1),
        ("Substituted 5 (بِرَبِّ النَّاسِ for بِرَبِّ الْفَلَقِ in 113:1)", 113, 1, 1, "قُلْ أَعُوذُ بِرَبِّ النَّاسِ", "substituted", 1),
        # Diacritic mistakes (5)
        ("Diacritic 1 (الْحِمْدُ kasra vs fatha in 1:2)", 1, 2, 2, "الْحِمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ", "diacritic_possible", 1),
        ("Diacritic 2 (رَبَّ fatha vs kasra in 1:2)", 1, 2, 2, "الْحَمْدُ لِلَّهِ رَبَّ الْعَالَمِينَ", "diacritic_possible", 1),
        ("Diacritic 3 (أُحَدٌ damma vs fatha in 112:1)", 112, 1, 1, "قُلْ هُوَ اللَّهُ أُحَدٌ", "diacritic_possible", 1),
        ("Diacritic 4 (يَلُدْ damma vs kasra in 112:3)", 112, 3, 3, "لَمْ يَلُدْ وَلَمْ يُولَدْ", "diacritic_possible", 1),
        ("Diacritic 5 (فَصَلِ missing shadda in 108:2)", 108, 2, 2, "فَصَلِ لِرَبِّكَ وَانْحَرْ", "diacritic_possible", 1),
    ]

    by_cat: dict[str, list[bool]] = {}
    detected = 0
    for name, surah, s_a, e_a, txt, err_type, min_cnt in scripted:
        rep = compare_recitation(corpus.get_ayat(surah, s_a, e_a), _tw(txt), mode="normal")
        ok = rep.counts[err_type] >= min_cnt
        by_cat.setdefault(err_type, []).append(ok)
        if ok:
            detected += 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:<54} {err_type}={rep.counts[err_type]}")

    cat_summary = {
        k: {"detected": sum(v), "total": len(v), "rate_pct": round((sum(v) / len(v)) * 100.0, 1)}
        for k, v in by_cat.items()
    }
    rate = round((detected / len(scripted)) * 100.0, 1)
    print(f"\nTRACK B2 SUMMARY: {detected}/{len(scripted)} scripted mistakes detected ({rate}%)\n")
    return {"total": len(scripted), "detected": detected, "detection_rate_pct": rate, "by_category": cat_summary}


def main() -> int:
    corpus = get_quran_corpus()
    transcriber = QuranTranscriber()

    track_a = run_track_a(corpus, transcriber)
    track_b1 = run_track_b1_audio_mistakes(corpus, transcriber)
    track_b2 = run_track_b2_scripted_mistakes(corpus)

    out_path = PROJECT_ROOT / "tmp_eval" / "eval_results.json"
    out_path.write_text(
        json.dumps(
            {"track_a": track_a, "track_b1_audio": track_b1, "track_b2_scripted": track_b2},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved full evaluation report to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
