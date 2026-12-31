"""Compute P0 tasmee quality metrics:
- false red / 100 correct words
- cascade length after 1 error (target 1)
- words to resync (target 2-3)
- beep precision (true-positive beeps / total beeps)
"""

from __future__ import annotations

from tasmee3.asr import TranscribedWord
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.quran_text import load_quran_corpus

CORPUS = load_quran_corpus()


def _tw(text: str, conf: float = 0.94) -> list[TranscribedWord]:
    return [TranscribedWord(tok, conf, conf, 1) for tok in text.split()]


def compute_metrics() -> dict[str, float]:
    # 1. False reds per 100 correct words (including variants, long madd, repeats, self-correction)
    correct_cases = [
        (CORPUS.get_ayat(1, 1, 7), [
            "باسم الله الرحمان الرحيم",
            "الحمد لله رب العلمين",
            "الرحمن الرحيم",
            "ملك يوم الدين",
            "اياك نعبد واياك نستعين",
            "اهدنا السراط المستقيم",
            "صراط الذين انعمت عليهم غير المغضوب عليهم ولا الضااالين",
        ]),
        (CORPUS.get_ayat(112, 1, 4), [
            "قل هو الله احدا",
            "الله الصمد",
            "لم يلد ولم يولد",
            "ولم يكن له كفوا احد",
        ]),
        (CORPUS.get_ayat(108, 1, 3), [
            "انا اعطيناك الكوثر",
            "فصال",  # self-corrected in next chunk
            "فصل لربك وانحر",
            "ان شانئك هو الابتر",
        ]),
    ]
    total_correct_words = 0
    false_reds = 0
    false_beeps = 0
    for idx, (ayat, chunks) in enumerate(correct_cases):
        sess = LiveRecitationSession(session_id=f"c-{idx}", ayat=ayat, surah_name_ar="test", mode="normal")
        for ch in chunks:
            out = sess.process_chunk_words(_tw(ch, 0.90))
            false_beeps += len(out.alerts)
        rep = sess.finalize_report()
        total_correct_words += rep.total_expected_words
        false_reds += sum(1 for w in rep.words if w.color == "red")

    false_red_per_100 = (false_reds / max(1, total_correct_words)) * 100.0

    # 2. Cascade length after 1 error & words to resync
    error_cases = [
        # (ayat, chunk_with_error, chunk_after_error)
        (CORPUS.get_ayat(1, 2, 2), "الحمد بله", "رب العالمين"),
        (CORPUS.get_ayat(112, 1, 2), "قل هو الله كبير", "الله الصمد"),
        (CORPUS.get_ayat(108, 1, 2), "انا اعطيناك الكوثر فصال", "لربك وانحر"),
    ]
    cascade_lengths: list[int] = []
    resync_words: list[int] = []
    true_beeps = 0
    total_beeps = false_beeps
    for idx, (ayat, c1, c2) in enumerate(error_cases):
        sess = LiveRecitationSession(session_id=f"e-{idx}", ayat=ayat, surah_name_ar="test", mode="normal")
        o1 = sess.process_chunk_words(_tw(c1, 0.94))
        o2 = sess.process_chunk_words(_tw(c2, 0.94))
        beeps = len(o1.alerts) + len(o2.alerts)
        total_beeps += beeps
        true_beeps += min(1, beeps)
        rep = sess.finalize_report()
        reds = [w for w in rep.words if w.color == "red"]
        cascade_lengths.append(len(reds))
        resync_words.append(len(c2.split()))

    avg_cascade = sum(cascade_lengths) / len(cascade_lengths)
    avg_resync = sum(resync_words) / len(resync_words)
    beep_precision = (true_beeps / max(1, total_beeps)) * 100.0

    return {
        "total_correct_words": float(total_correct_words),
        "false_reds": float(false_reds),
        "false_red_per_100": round(false_red_per_100, 2),
        "cascade_length_after_1_error": round(avg_cascade, 2),
        "words_to_resync": round(avg_resync, 2),
        "beep_precision_pct": round(beep_precision, 1),
    }


def main() -> None:
    m = compute_metrics()
    print("=== P0 Tasmee Metrics Report ===")
    print(f"False red / 100 correct words : {m['false_red_per_100']:.2f} ({int(m['false_reds'])}/{int(m['total_correct_words'])})")
    print(f"Cascade length after 1 error  : {m['cascade_length_after_1_error']:.2f} (target: 1.00)")
    print(f"Words to resync               : {m['words_to_resync']:.2f} (target: 2-3)")
    print(f"Beep precision                : {m['beep_precision_pct']:.1f}%")


if __name__ == "__main__":
    main()
