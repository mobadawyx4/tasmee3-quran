"""Blind Arabic Quran speech recognition via whisper.cpp (pywhispercpp).

IMPORTANT: Never pass the expected ayah text as an initial prompt.
Transcription must always remain strictly blind so real recitation errors
are never masked by prompt bias.
"""

from __future__ import annotations

import math
import os
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import _pywhispercpp as pw
import numpy as np
from pywhispercpp.model import Model

from tasmee3.audio import load_audio_float32
from tasmee3.config import AUDIO_SAMPLE_RATE, MODEL_SHA256, MODEL_SIZE_BYTES, get_model_path
from tasmee3.model_manager import ModelChecksumError, compute_sha256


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


def split_audio_on_pauses(
    audio: np.ndarray,
    sr: int = AUDIO_SAMPLE_RATE,
    min_chunk_s: float = 3.0,
    max_chunk_s: float = 12.0,
    hard_max_chunk_s: float = 20.0,
    min_silence_s: float = 0.25,
) -> list[np.ndarray]:
    """Split multi-ayah audio into natural breath/pause chunks (~3-12s).

    tarteel-ai/whisper-base-ar-quran was fine-tuned on single-ayah utterances
    without timestamp tokens. Splitting long recordings at natural silent pauses
    keeps chunks inside the model's training distribution and prevents segment
    skipping on 15-30s+ recordings.
    """
    if len(audio) <= int(max_chunk_s * sr):
        return [audio]

    frame = int(0.02 * sr)  # 20 ms analysis frames
    n_frames = len(audio) // frame
    if n_frames == 0:
        return [audio]

    trimmed = audio[: n_frames * frame].reshape(n_frames, frame)
    rms = np.sqrt(np.mean(trimmed * trimmed, axis=1))
    speech_level = float(np.percentile(rms, 85))
    thresh = max(0.008, speech_level * 0.12)
    silent = rms < thresh
    min_sil_frames = max(1, int(min_silence_s / 0.02))

    # Locate contiguous silent regions (natural breath/ayah pauses)
    pauses: list[tuple[int, float]] = []
    i = 0
    while i < n_frames:
        if silent[i]:
            j = i
            while j < n_frames and silent[j]:
                j += 1
            if j - i >= min_sil_frames:
                mid = (i + j) // 2
                pauses.append((mid * frame, (j - i) * 0.02))
            i = j
        else:
            i += 1

    chunks: list[np.ndarray] = []
    start = 0
    total = len(audio)
    while start < total:
        remaining = total - start
        if remaining <= int(max_chunk_s * sr):
            chunks.append(audio[start:total])
            break
        # Keep chunks slightly tighter (~3-10s) when natural pauses exist, so
        # Whisper never skips a leading Basmala when merged with Ayah 2.
        lo = start + int(min_chunk_s * sr)
        hi = start + int(max_chunk_s * sr)
        candidates = [p for p in pauses if lo <= p[0] <= hi]
        if candidates:
            # Prefer a natural pause closest to the start of the window if long enough (>=0.3s),
            # otherwise the longest natural pause in the target window.
            cut = max(candidates, key=lambda p: p[1])[0]
        else:
            hi2 = min(total, start + int(hard_max_chunk_s * sr))
            f_lo = min(n_frames - 1, lo // frame)
            f_hi = min(n_frames, max(f_lo + 1, hi2 // frame))
            best_f = f_lo + int(np.argmin(rms[f_lo:f_hi]))
            cut = best_f * frame
            if cut <= start:
                cut = min(total, start + int(max_chunk_s * sr))
        chunks.append(audio[start:cut])
        start = cut

    # Drop empty or near-silent trailing chunks that could trigger Whisper hallucinations
    non_silent: list[np.ndarray] = []
    for ch in chunks:
        if len(ch) < int(0.2 * sr):
            continue
        ch_rms = float(np.sqrt(np.mean(ch * ch)))
        if ch_rms >= 0.003:
            non_silent.append(ch)
    return non_silent or [audio]


def _extract_words_from_ctx(ctx) -> list[TranscribedWord]:
    """Extract UTF-8 reassembled words and per-word token probabilities from whisper.cpp ctx."""
    eot_id = pw.whisper_token_eot(ctx)
    n_segments = pw.whisper_full_n_segments(ctx)

    byte_buf = bytearray()
    byte_probs: list[float] = []

    for seg_idx in range(n_segments):
        n_tokens = pw.whisper_full_n_tokens(ctx, seg_idx)
        if byte_buf and byte_buf[-1] != ord(" "):
            byte_buf.append(ord(" "))
            byte_probs.append(1.0)
        for tok_idx in range(n_tokens):
            tok_id = pw.whisper_full_get_token_id(ctx, seg_idx, tok_idx)
            if tok_id >= eot_id:
                continue
            tok_bytes = pw.whisper_token_to_bytes(ctx, tok_id)
            if not tok_bytes:
                continue
            prob = float(pw.whisper_full_get_token_p(ctx, seg_idx, tok_idx))
            prob = max(1e-6, min(1.0, prob))
            byte_buf.extend(tok_bytes)
            byte_probs.extend([prob] * len(tok_bytes))

    if not byte_buf:
        return []

    words: list[TranscribedWord] = []
    cur_bytes = bytearray()
    cur_probs: list[float] = []
    whitespace_bytes = {ord(" "), ord("\t"), ord("\n"), ord("\r")}

    def _flush() -> None:
        if not cur_bytes:
            return
        word_text = cur_bytes.decode("utf-8", errors="replace").strip()
        if word_text:
            mean_logp = sum(math.log(p) for p in cur_probs) / len(cur_probs)
            geo_mean = math.exp(mean_logp)
            min_p = min(cur_probs)
            tok_cnt = 1
            for k in range(1, len(cur_probs)):
                if cur_probs[k] != cur_probs[k - 1]:
                    tok_cnt += 1
            words.append(
                TranscribedWord(
                    text=word_text,
                    confidence=round(geo_mean, 4),
                    min_token_prob=round(min_p, 4),
                    token_count=tok_cnt,
                )
            )
        cur_bytes.clear()
        cur_probs.clear()

    for b, p in zip(byte_buf, byte_probs):
        if b in whitespace_bytes:
            _flush()
        else:
            cur_bytes.append(b)
            cur_probs.append(p)
    _flush()

    return words


# Split chunks are at most 20s (hard cap in split_audio_on_pauses). Using a
# 1024-token audio context (~20.5s) avoids padding every chunk to whisper.cpp's
# full 30s window while preserving exact transcriptions on the 12-passage
# recitation evaluation corpus (validated to produce identical words at 1024
# vs. the default 1500-token window).
WHISPER_AUDIO_CTX = 1024


class QuranTranscriber:
    """Thread-safe wrapper around pywhispercpp for strictly blind Arabic Quran ASR."""

    def __init__(
        self,
        model_path: Optional[Path] = None,
        n_threads: Optional[int] = None,
    ) -> None:
        self._model_path = model_path or get_model_path()
        self._n_threads = n_threads or max(1, min(6, (os.cpu_count() or 4) - 1))
        self._model: Optional[Model] = None
        self._lock = threading.Lock()

    def warm_up(self) -> bool:
        """Preload the model (and verify its checksum) in the background.

        Returns True when the model is ready. Never raises: if the model is
        missing or corrupted, the first real transcription request will surface
        the usual actionable error.
        """
        try:
            with self._lock:
                self._ensure_loaded()
            return True
        except Exception:  # noqa: BLE001
            return False

    def _ensure_loaded(self) -> Model:
        if self._model is None:
            if not self._model_path.exists():
                raise FileNotFoundError(
                    f"Whisper GGML model not found at {self._model_path}. "
                    "Download the model first."
                )
            # Verify SHA-256 checksum once before loading the official bundled GGML model
            if self._model_path.stat().st_size == MODEL_SIZE_BYTES:
                actual_hash = compute_sha256(self._model_path)
                if actual_hash != MODEL_SHA256:
                    self._model_path.unlink(missing_ok=True)
                    raise ModelChecksumError(
                        "فشل التحقق من سلامة ملف النموذج (SHA-256). يرجى إعادة تحميل النموذج."
                    )
            self._model = Model(
                str(self._model_path),
                n_threads=self._n_threads,
                print_realtime=False,
                print_progress=False,
                print_timestamps=False,
                single_segment=False,
                redirect_whispercpp_logs_to=None,
            )
        return self._model

    def transcribe_array(self, audio: np.ndarray) -> TranscriptionResult:
        """Transcribe a 16 kHz mono float32 numpy array strictly blindly (no prompt)."""
        if audio.ndim != 1:
            audio = audio.reshape(-1)
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        duration_sec = float(len(audio)) / float(AUDIO_SAMPLE_RATE)

        if len(audio) < int(AUDIO_SAMPLE_RATE * 0.15):
            return TranscriptionResult(
                raw_text="",
                words=(),
                mean_confidence=0.0,
                duration_seconds=duration_sec,
                chunk_count=0,
            )

        chunks = split_audio_on_pauses(audio, sr=AUDIO_SAMPLE_RATE)
        all_words: list[TranscribedWord] = []

        with self._lock:
            model = self._ensure_loaded()
            for chunk in chunks:
                # Strictly blind transcription: NEVER pass expected text as initial_prompt!
                segments = model.transcribe(
                    chunk,
                    language="ar",
                    translate=False,
                    initial_prompt="",
                    no_context=True,
                    no_timestamps=True,
                    temperature=0.0,
                    extract_probability=True,
                    audio_ctx=WHISPER_AUDIO_CTX,
                )
                chunk_words = _extract_words_from_ctx(model._ctx)
                if chunk_words:
                    all_words.extend(chunk_words)
                else:
                    fallback_text = " ".join(
                        s.text.strip() for s in segments if s.text.strip()
                    ).strip()
                    valid_probs = [
                        s.probability
                        for s in segments
                        if s.probability is not None and not math.isnan(s.probability)
                    ]
                    seg_conf = (
                        sum(valid_probs) / len(valid_probs) if valid_probs else 0.0
                    )
                    for tok in fallback_text.split():
                        if tok:
                            all_words.append(
                                TranscribedWord(
                                    text=tok,
                                    confidence=round(seg_conf, 4),
                                    min_token_prob=round(seg_conf, 4),
                                    token_count=1,
                                )
                            )

        raw_text = " ".join(w.text for w in all_words)
        mean_conf = (
            sum(w.confidence for w in all_words) / len(all_words) if all_words else 0.0
        )

        return TranscriptionResult(
            raw_text=raw_text,
            words=tuple(all_words),
            mean_confidence=round(mean_conf, 4),
            duration_seconds=duration_sec,
            chunk_count=len(chunks),
        )

    def transcribe_file(self, audio_path: Path) -> TranscriptionResult:
        """Load an audio file as 16 kHz mono float32 and transcribe blindly."""
        audio = load_audio_float32(audio_path)
        return self.transcribe_array(audio)
