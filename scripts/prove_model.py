#!/usr/bin/env python3
"""Gate 1 Proof of Model: download/verify GGML model and run blind transcription on 3 samples."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tasmee3.asr import QuranTranscriber
from tasmee3.model_manager import ModelManager
from tasmee3.quran_text import get_quran_corpus


def main() -> int:
    print("=== 1. Verifying bundled Tanzil Quran text ===")
    corpus = get_quran_corpus()
    print(f"Verified: {corpus.surah_count} surahs, {corpus.total_ayah_count} ayat.\n")

    print("=== 2. Ensuring GGML model (with SHA-256 verification) ===")
    manager = ModelManager()
    last_pct = [-1]

    def _on_progress(downloaded: int, total: int) -> None:
        pct = int((downloaded / total) * 100) if total else 0
        if pct >= last_pct[0] + 10:
            last_pct[0] = pct
            print(
                f"  Downloading: {pct}% ({downloaded / 1_048_576:.1f} / {total / 1_048_576:.1f} MiB)",
                flush=True,
            )

    model_path = manager.ensure_model(progress_callback=_on_progress)
    print(f"Model ready and SHA-256 verified: {model_path}\n")

    sample_dir = PROJECT_ROOT / "tmp_eval" / "gate1"
    samples = [
        ("Al-Fatiha 1:1-4 (Husary)", 1, 1, 4, sample_dir / "fatiha_proper.wav"),
        ("Al-Ikhlas 112:1-4 (Alafasy)", 112, 1, 4, sample_dir / "ikhlas_1_4_alafasy.wav"),
        ("Al-Kawthar 108:1-3 (Husary)", 108, 1, 3, sample_dir / "kawthar_1_3_husary.wav"),
    ]

    transcriber = QuranTranscriber(model_path=model_path)

    print("=== 3. Blind Transcription Results (NO expected text prompt) ===")
    for label, surah_num, start_a, end_a, wav_path in samples:
        if not wav_path.exists():
            print(f"[SKIP] Missing audio file: {wav_path}")
            continue
        ayat = corpus.get_ayat(surah_num, start_a, end_a)
        expected = " ".join(a.text for a in ayat)
        result = transcriber.transcribe_file(wav_path)
        print(f"\n--- {label} ({result.duration_seconds:.2f}s) ---")
        print(f"Expected (Tanzil Uthmani): {expected}")
        print(f"Blind ASR (with tashkeel): {result.raw_text}")
        print(f"Mean confidence: {result.mean_confidence:.4f}")
        print("Per-word confidence:")
        for w in result.words:
            print(f"  {w.text:<20}  conf={w.confidence:.3f}  min_tok={w.min_token_prob:.3f}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
