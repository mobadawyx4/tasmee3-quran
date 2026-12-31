"""Offline Arabic Quran speech recognition via Golden Quran Tasmee Engine (v0.8.1).

Replaces the legacy Whisper (pywhispercpp) backend with Golden Quran's native C
acoustic recognizer (`model.tsm`, 24.6 MB, CC BY-SA 4.0) while keeping acoustic
decoding strictly blind (never calling `tsm_engine_expect`).
"""

from __future__ import annotations

import array
import ctypes
import threading
from ctypes import POINTER, c_float, c_void_p
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Optional

import numpy as np

from tasmee3.audio import load_audio_float32
from tasmee3.config import AUDIO_SAMPLE_RATE, DEFAULT_UNCERTAIN_THRESHOLD, get_model_path
from tasmee3.quran_text import Ayah

if TYPE_CHECKING:
    from tasmee3.engine.compare import ComparisonReport
    from tasmee3.engine.similar_verse import SimilarVerseIndex
    from tasmee3.golden_engine import GoldenMitigatedSession, GoldenNative


@dataclass(frozen=True)
class TranscribedWord:
    text: str
    confidence: float
    min_token_prob: float
    token_count: int

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TranscriptionResult:
    raw_text: str
    words: tuple[TranscribedWord, ...]
    mean_confidence: float
    duration_seconds: float
    chunk_count: int = 1
    language: str = "ar"

    def to_dict(self) -> dict:
        return {
            "raw_text": self.raw_text,
            "words": [w.to_dict() for w in self.words],
            "mean_confidence": round(self.mean_confidence, 4),
            "duration_seconds": round(self.duration_seconds, 2),
            "chunk_count": self.chunk_count,
            "language": self.language,
        }


class QuranTranscriber:
    """Thread-safe Golden Quran Tasmee Engine backend for desktop check & live modes."""

    def __init__(
        self,
        model_path: Optional[Path] = None,
        n_threads: Optional[int] = None,
    ) -> None:
        self._model_path = model_path or get_model_path()
        self._n_threads = n_threads
        self._native: Optional["GoldenNative"] = None
        self._model: Optional[c_void_p] = None
        self._lock = threading.Lock()

    def warm_up(self) -> bool:
        """Preload model.tsm + word_spans.json in the background. Never raises."""
        try:
            with self._lock:
                self._ensure_loaded()
            return True
        except Exception:  # noqa: BLE001
            return False

    def _ensure_loaded(self) -> tuple["GoldenNative", c_void_p]:
        from tasmee3.golden_engine import get_golden_native

        if self._native is None:
            self._native = get_golden_native()
        if self._model is None:
            self._model = self._native.load_model(self._model_path)
            # Parse word_spans.json once alongside model load
            self._native.table()
        return self._native, self._model

    def close(self) -> None:
        with self._lock:
            if self._native is not None and self._model is not None:
                self._native.free_model(self._model)
                self._model = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # noqa: BLE001
            pass

    def transcribe_array(self, audio: np.ndarray, *, mic_gain: float = 1.0) -> TranscriptionResult:
        """Run blind Golden acoustic recognition on 16 kHz mono float32 PCM (with 1 s lead silence)."""
        from tasmee3.audio_prep import preprocess_pcm
        from tasmee3.golden_engine import CHUNK_SAMPLES, LEAD_SILENCE_SAMPLES

        if audio.ndim != 1:
            audio = audio.reshape(-1)
        audio = preprocess_pcm(audio, sample_rate=AUDIO_SAMPLE_RATE, mic_gain=mic_gain)
        duration_sec = float(len(audio)) / float(AUDIO_SAMPLE_RATE)

        if len(audio) < int(AUDIO_SAMPLE_RATE * 0.15):
            return TranscriptionResult(
                raw_text="",
                words=(),
                mean_confidence=0.0,
                duration_seconds=duration_sec,
                chunk_count=0,
            )

        with self._lock:
            native, model_handle = self._ensure_loaded()

        eng = native._lib.tsm_engine_new(model_handle)
        if not eng:
            raise MemoryError("tsm_engine_new failed")

        finals: list[str] = []
        try:
            # Internal 1.0 s leading silence
            zeros = (c_float * CHUNK_SAMPLES)()
            for _ in range(max(1, LEAD_SILENCE_SAMPLES // CHUNK_SAMPLES)):
                native._lib.tsm_engine_feed(eng, zeros, CHUNK_SAMPLES)
                self._collect_finals(native, eng, finals)

            buf = array.array("f")
            buf.frombytes(audio.tobytes())
            at = 0
            n = len(buf)
            chunks = 0
            while at < n:
                take = min(CHUNK_SAMPLES, n - at)
                sl = buf[at : at + take]
                base = sl.buffer_info()[0]
                native._lib.tsm_engine_feed(eng, ctypes.cast(base, POINTER(c_float)), take)
                at += take
                chunks += 1
                self._collect_finals(native, eng, finals)

            native._lib.tsm_engine_end(eng)
            self._collect_finals(native, eng, finals)
        finally:
            native._lib.tsm_engine_free(eng)

        readable_takes = [native.readable(f) for f in finals if f]
        raw_text = " ".join(readable_takes).strip()
        words = tuple(
            TranscribedWord(text=tok, confidence=0.95, min_token_prob=0.95, token_count=1)
            for tok in raw_text.split()
            if tok
        )
        return TranscriptionResult(
            raw_text=raw_text,
            words=words,
            mean_confidence=0.95 if words else 0.0,
            duration_seconds=duration_sec,
            chunk_count=max(1, len(finals)),
        )

    @staticmethod
    def _collect_finals(native: "GoldenNative", eng: c_void_p, finals: list[str]) -> None:
        from tasmee3.golden_engine import _EVENT_KINDS, _Event, _clean_phonemes, _from_cps

        ev = _Event()
        while native._lib.tsm_engine_poll(eng, ctypes.byref(ev)):
            kind = _EVENT_KINDS[ev.kind] if 0 <= ev.kind < len(_EVENT_KINDS) else "error"
            if kind == "final":
                cleaned = _clean_phonemes(_from_cps(ev.text, ev.n))
                if cleaned:
                    finals.append(cleaned)

    def check_passage(
        self,
        audio: np.ndarray,
        ayat: list[Ayah],
        *,
        mode: str = "normal",
        confidence_threshold: float = DEFAULT_UNCERTAIN_THRESHOLD,
        start_word_offset: int = 0,
        similar_index: Optional["SimilarVerseIndex"] = None,
        similar_index_getter: Optional[object] = None,
        alert_sensitivity: str = "normal",
    ) -> tuple["ComparisonReport", TranscriptionResult]:
        """Grade a full recording against `ayat` through Golden + all 5 app-side mitigations."""
        from tasmee3.golden_engine import GoldenMitigatedSession

        if audio.ndim != 1:
            audio = audio.reshape(-1)
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        duration_sec = float(len(audio)) / float(AUDIO_SAMPLE_RATE)

        with self._lock:
            native, model_handle = self._ensure_loaded()

        gsess = GoldenMitigatedSession(
            native=native,
            model_handle=model_handle,
            ayat=ayat,
            mode=mode,
            start_word_offset=start_word_offset,
            alert_sensitivity=alert_sensitivity,
        )
        try:
            if len(audio) >= int(AUDIO_SAMPLE_RATE * 0.10):
                gsess.feed_audio(audio)
                gsess.end_audio()
            else:
                gsess.end_audio()
            report = gsess.build_report(
                similar_index=similar_index,
                similar_index_getter=similar_index_getter,
            )
            raw_text = report.transcribed_text
            tr = TranscriptionResult(
                raw_text=raw_text,
                words=tuple(
                    TranscribedWord(text=t, confidence=0.95, min_token_prob=0.95, token_count=1)
                    for t in raw_text.split()
                    if t
                ),
                mean_confidence=0.95 if raw_text else 0.0,
                duration_seconds=duration_sec,
                chunk_count=max(1, len(gsess.all_finals)),
            )
            return report, tr
        finally:
            gsess.close()

    def create_golden_session(
        self,
        ayat: list[Ayah],
        *,
        mode: str = "normal",
        start_word_offset: int = 0,
        alert_sensitivity: str = "normal",
    ) -> "GoldenMitigatedSession":
        """Create a streaming GoldenMitigatedSession for progressive live recitation."""
        from tasmee3.golden_engine import GoldenMitigatedSession, get_golden_native

        native = self._native or get_golden_native()
        self._native = native

        def _lazy_load():
            with self._lock:
                return self._ensure_loaded()

        return GoldenMitigatedSession(
            native=native,
            model_handle=self._model,
            model_loader=_lazy_load,
            ayat=ayat,
            mode=mode,
            start_word_offset=start_word_offset,
            alert_sensitivity=alert_sensitivity,
        )

    def transcribe_file(self, audio_path: Path) -> TranscriptionResult:
        """Load an audio file as 16 kHz mono float32 and transcribe blindly."""
        audio = load_audio_float32(audio_path)
        return self.transcribe_array(audio)
