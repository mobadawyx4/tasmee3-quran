"""Progressive live recitation alignment engine for Tasmee3 (الوضع المباشر).

Key guarantees:
1. Overlapping chunks are deduplicated cleanly at chunk boundaries so words
   crossing a 3-5s cut are never lost or double-counted.
2. In 'light' (خفيف) and 'normal' (عادي) modes, global DP window alignment
   keeps the reciter moving: mistakes underline red + play a single alert beep
   without blocking or stopping the pointer; correct words keep revealing green;
   immediate repetition and self-correction remain unpenalized.
3. In 'strict' (صارم) mode, the pointer holds on a wrong word until corrected
   or skipped via «تخطي».
4. Full continuous audio is held in RAM only during the session and reconciled
   against the full blind transcription before finalizing (then immediately
   wiped) so a phrase the user actually recited is never falsely marked missing
   due to a live chunk cut.
5. **Phase 2 mitigations** (all active by default, configurable via `mode`):
   - **Extra/repeated-word detection**: Golden phoneme stream is monitored; if a word
     repeats beyond the expected sequence it is marked `extra` (not penalized if the
     user self-corrects immediately, per existing forgiveness rules).
   - **Stalled-session finalization**: If words remain in `pending`/`current` state
     beyond [TAIL_SETTLE_MS] after speech has clearly ended, the session is
     automatically finalized as missing/wrong with a single beep and resynced so
     the reciter never gets stuck.
   - **Similar-verse slip detection**: When Golden stalls or heard phonemes match a
     similar ayah (via `SimilarVerseIndex`), a side-by-side slip notice is shown
     to the user.
   - **Near-twin letter comparison** (strict mode only): Letters `ض↔ظ`, `ص↔س`,
     `ط↔ت`, `ض↔د` are compared hear vs expected; strict mode flags as possible
     pronunciation mistakes (amber + reason), normal mode keeps Golden forgiveness.
   - **Leading silence**: The engine internally prepends 1 s of silence so the user
     must never wait or change behavior; the lead is fed automatically.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

from tasmee3.asr import TranscribedWord
from tasmee3.config import AUDIO_SAMPLE_RATE, DEFAULT_UNCERTAIN_THRESHOLD
from tasmee3.engine.align import ActualWord, _pair_matches_single, align_words
from tasmee3.engine.compare import (
    BASMALA_WORDS,
    ISTIADHA_WORDS,
    ComparisonReport,
    WordDiff,
    _compute_score,
    _starts_with_phrase,
    compare_recitation,
    strip_istiadha_basmala_prefixes,
)
from tasmee3.engine.diacritics import DiacriticDiff, compare_word_diacritics
from tasmee3.engine.normalize import (
    ReferenceWord,
    normalize_word,
    tokenize_plain_text,
    tokenize_reference_ayat,
    words_match,
)
from tasmee3.engine.variants import (
    DEFAULT_SENSITIVITY,
    effective_red_threshold,
    get_sensitivity_config,
    is_accepted_variant,
)
from tasmee3.quran_text import Ayah
from tasmee3.engine.similar_verse import SimilarVerseIndex


@dataclass
class LiveWordSlot:
    index: int
    ref: ReferenceWord
    # "hidden" | "correct" | "diacritic_possible" | "uncertain" | "error" | "missing" | "hinted"
    status: str = "hidden"
    layer1_status: str = "pending"
    color: str = "hidden"
    actual: Optional[str] = None
    confidence: Optional[float] = None
    low_confidence: bool = False
    diacritic_diffs: tuple[DiacriticDiff, ...] = ()
    note_ar: Optional[str] = None
    alert_played: bool = False
    skipped_by_user: bool = False
    hinted: bool = False
    self_corrected: bool = False
    harakat_reason: Optional[str] = None

    def to_live_dict(self, is_pointer: bool) -> dict[str, Any]:
        revealed = self.status != "hidden"
        return {
            "index": self.index,
            "surah": self.ref.surah,
            "ayah": self.ref.ayah,
            "word_index_in_ayah": self.ref.word_index_in_ayah,
            "status": self.status,
            "color": self.color,
            "revealed": revealed,
            "is_pointer": is_pointer,
            "expected": self.ref.text if revealed else None,
            "actual": self.actual,
            "confidence": self.confidence,
            "low_confidence": self.low_confidence,
            "diacritic_diffs": [d.to_dict() for d in self.diacritic_diffs],
            "note_ar": self.note_ar,
            "harakat_reason": self.harakat_reason,
            "red_underline": self.status in ("error", "missing"),
            "skipped_by_user": self.skipped_by_user,
            "hinted": self.hinted,
            "self_corrected": self.self_corrected,
        }


@dataclass
class ExtraWordRecord:
    before_index: int
    text: str
    confidence: Optional[float]
    low_confidence: bool
    ayah: Optional[int]


@dataclass
class PendingMismatch:
    """Unconfirmed mismatch hypothesis waiting for 2-3 confirming words or self-correction."""

    slot_index: int
    spoken_words: list[ActualWord]
    created_at: float
    ayah: int


@dataclass
class LiveChunkOutcome:
    chunk_text: str
    chunk_word_count: int
    pointer: int
    total_words: int
    completed: bool
    should_alert: bool
    alert_reason: Optional[str]
    can_skip: bool
    can_hint: bool
    words: list[dict[str, Any]]
    extra_words: list[dict[str, Any]]
    counts: dict[str, int]
    latency_ms: float = 0.0
    last_spoken_word: Optional[str] = None
    last_confirmed_index: Optional[int] = None
    mode: str = "normal"
    alerts: list[dict[str, Any]] = field(default_factory=list)
    recitation_started: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_text": self.chunk_text,
            "chunk_word_count": self.chunk_word_count,
            "pointer": self.pointer,
            "total_words": self.total_words,
            "completed": self.completed,
            "should_alert": self.should_alert,
            "alert_reason": self.alert_reason,
            "alert_count": len(self.alerts),
            "alerts": self.alerts,
            "can_skip": self.can_skip,
            "can_hint": self.can_hint,
            "words": self.words,
            "extra_words": self.extra_words,
            "counts": self.counts,
            "latency_ms": round(self.latency_ms, 1),
            "last_spoken_word": self.last_spoken_word,
            "last_confirmed_index": self.last_confirmed_index,
            "mode": self.mode,
            "recitation_started": self.recitation_started,
            "waiting_for_start": not self.recitation_started,
        }


class LiveRecitationSession:
    """Stateful progressive alignment session for a single live recitation."""

    def __init__(
        self,
        *,
        session_id: str,
        ayat: list[Ayah],
        surah_name_ar: str,
        mode: str = "normal",
        confidence_threshold: float = DEFAULT_UNCERTAIN_THRESHOLD,
        alert_sensitivity: str = DEFAULT_SENSITIVITY,
        start_word_offset: int = 0,
    ) -> None:
        if mode not in ("light", "normal", "strict"):
            raise ValueError("mode must be 'light', 'normal', or 'strict'.")
        if not ayat:
            raise ValueError("At least one Ayah is required.")

        self.session_id = session_id
        self.ayat = list(ayat)
        self.surah = ayat[0].surah
        self.surah_name_ar = surah_name_ar
        self.start_ayah = ayat[0].ayah
        self.end_ayah = ayat[-1].ayah
        self.mode = mode
        self.alert_sensitivity = str(alert_sensitivity or DEFAULT_SENSITIVITY).strip().lower()
        sens_cfg = get_sensitivity_config(self.alert_sensitivity)
        # Unify live threshold with final report sensitivity so amber never beeps
        # and zero words beep in live mode if they end green/amber in final report.
        self.confidence_threshold = (
            max(confidence_threshold, sens_cfg["red_min_confidence"])
            if self.alert_sensitivity == "calm"
            else sens_cfg["red_min_confidence"]
        )
        self.start_word_offset = max(0, int(start_word_offset))

        all_ref_words: list[ReferenceWord] = tokenize_reference_ayat(ayat)
        if self.start_word_offset > 0 and self.start_word_offset < len(all_ref_words):
            self.ref_words = all_ref_words[self.start_word_offset :]
        else:
            self.ref_words = all_ref_words
        self.expected_text = " ".join(w.text for w in self.ref_words)

        self.slots: list[LiveWordSlot] = [
            LiveWordSlot(index=i, ref=rw) for i, rw in enumerate(self.ref_words)
        ]
        self.pointer: int = 0
        self.extra_words: list[ExtraWordRecord] = []
        self._extra_alert_keys: set[str] = set()

        self.stripped_istiadha: bool = False
        self.leading_basmala: str = (
            "required"
            if (self.surah == 1 and self.start_ayah == 1 and self.start_word_offset == 0)
            else (
                "omitted"
                if (
                    self.start_ayah == 1
                    and self.start_word_offset == 0
                    and self.surah != 9
                    and ayat[0].bismillah
                )
                else "not_applicable"
            )
        )
        self._has_received_words: bool = False
        self.recitation_started: bool = False
        self.red_decisions: list[dict[str, Any]] = []
        self.last_spoken_word: Optional[str] = None
        self.last_confirmed_index: Optional[int] = None
        self._prev_chunk_tail: list[str] = []
        self.raw_chunks: list[str] = []
        # In-memory seamless full audio (strictly RAM-only, wiped on finish/cancel)
        self.full_audio_parts: list[np.ndarray] = []
        self.total_duration_seconds: float = 0.0
        self.chunk_latencies_ms: list[float] = []
        self.created_at = time.monotonic()
        self.updated_at = self.created_at
        self.finished: bool = False
        self.reconciled_with_full_audio: bool = False
        # True when the previous chunk ended mid-speech, meaning a trailing token may have
        # been cut in the middle of a long madd/word. The next chunk is then transcribed from
        # a continuous suffix of the full RAM buffer to restore enough ASR context.
        self.awaiting_recovery: bool = False
        # Stalled-session watchdog & optional streaming Golden engine handle
        self._stall_timeout_s: float = 4.5
        self._last_progress_wall: float = self.created_at
        self._golden_session: Any = None
        self._golden_similar_slip: Optional[dict[str, Any]] = None
        # P0-1 / P1-4: Pending mismatch hypothesis buffer & self-correction window
        self._pending: Optional[PendingMismatch] = None
        self.self_correction_window_s: float = 1.5
        self.confirm_words_needed: int = 2
        # Golden path: per-slot chunk observations waiting for 2-chunk confirmation.
        # First observation is amber (uncertain) with no beep; second commits red + one beep.
        self._golden_mismatch_seen: dict[int, int] = {}
        # P0-3: Recognized-word history [(slot_index, norm_word, timestamp), ...]
        self._recognized_history: list[tuple[int, str, float]] = []
        self.lock = threading.Lock()

    MAX_FULL_AUDIO_SAMPLES = 5 * 60 * AUDIO_SAMPLE_RATE  # 5-minute RAM cap
    STALLED_FINALIZE_MODE = "finalize"  # options: "finalize" | "resync" | "none"

    def append_audio_samples(self, samples: np.ndarray, overlap_seconds: float = 0.0) -> None:
        """Append only the non-overlapping tail of a live chunk into the RAM-only full buffer."""
        if samples is None or len(samples) == 0:
            return
        skip_samples = max(0, int(round(overlap_seconds * AUDIO_SAMPLE_RATE)))
        if skip_samples < len(samples):
            with self.lock:
                if self.finished:
                    return
                cur_total = sum(len(p) for p in self.full_audio_parts)
                if cur_total >= self.MAX_FULL_AUDIO_SAMPLES:
                    return
                remaining = self.MAX_FULL_AUDIO_SAMPLES - cur_total
                chunk = samples[skip_samples : skip_samples + remaining]
                self.full_audio_parts.append(np.ascontiguousarray(chunk, dtype=np.float32))

    def get_full_audio_and_clear(self) -> Optional[np.ndarray]:
        """Return concatenated full audio for final reconciliation and wipe RAM buffer immediately."""
        with self.lock:
            if not self.full_audio_parts:
                return None
            full = np.concatenate(self.full_audio_parts)
            self.full_audio_parts.clear()
            return full

    def get_recent_audio(self, max_seconds: float = 12.0) -> Optional[np.ndarray]:
        """Return a continuous suffix of the in-memory audio buffer (for mid-speech recovery).

        Does NOT clear the buffer; final wipe still happens on finish/cancel.
        """
        max_samples = max(1, int(max_seconds * AUDIO_SAMPLE_RATE))
        if max_samples <= 0:
            return None
        with self.lock:
            if not self.full_audio_parts:
                return None
            selected: list[np.ndarray] = []
            remaining = max_samples
            for part in reversed(self.full_audio_parts):
                if remaining <= 0:
                    break
                if len(part) <= remaining:
                    selected.append(part)
                    remaining -= len(part)
                else:
                    selected.append(part[-remaining:])
                    remaining = 0
            if not selected:
                return None
            selected.reverse()
            return np.concatenate(selected).astype(np.float32, copy=False)

    def clear_audio_buffer(self) -> None:
        with self.lock:
            self.full_audio_parts.clear()
            self.awaiting_recovery = False
            self._golden_mismatch_seen.clear()
            if self._golden_session is not None:
                try:
                    self._golden_session.close()
                except Exception:  # noqa: BLE001
                    pass
                self._golden_session = None

    def attach_golden_session(self, golden_session: Any) -> None:
        """Attach a streaming GoldenMitigatedSession to back this live session."""
        with self.lock:
            if hasattr(golden_session, "alert_sensitivity"):
                golden_session.alert_sensitivity = self.alert_sensitivity
            self._golden_session = golden_session

    def has_golden_session(self) -> bool:
        return self._golden_session is not None

    def _sync_slots_from_golden(
        self,
        alerts: list[dict[str, Any]],
        *,
        confirm_mismatches: bool = True,
    ) -> None:
        """Project GoldenMitigatedSession word states onto LiveWordSlots (under lock).

        A Golden mismatch is first shown as amber (uncertain) with NO beep; it only
        becomes red with one beep after a second chunk confirms the same word is still
        mismatched. A self-correction before confirmation clears the pending amber
        and shows green «صححتها بنفسك». Stall-watchdog callers pass
        ``confirm_mismatches=False`` because the 4.5 s timeout already confirmed it.
        """
        from tasmee3.golden_engine import _harakat_note_and_diffs, _near_twin_note_and_diffs

        gsess = self._golden_session
        if gsess is None:
            return
        mapped = gsess.map_to_tanzil_slots()
        calm_isolated: set[int] = set()
        if self.alert_sensitivity == "calm" and hasattr(gsess, "calm_isolated_substitutions"):
            if hasattr(gsess, "alert_sensitivity"):
                gsess.alert_sensitivity = self.alert_sensitivity
            calm_isolated = gsess.calm_isolated_substitutions(mapped)
        total = len(self.slots)
        first_unjudged: Optional[int] = None
        last_confirmed: Optional[int] = None
        # Track the furthest slot index that Golden has already judged correct/harakat
        # so mismatches are only confirmed RED after following words advance past them.
        furthest_correct_idx = -1
        for entry in mapped:
            if entry["golden_status"] in ("correct", "harakat"):
                e_idx = int(entry["slot_index"])
                if e_idx > furthest_correct_idx:
                    furthest_correct_idx = e_idx

        for entry in mapped:
            idx = entry["slot_index"]
            if not (0 <= idx < total):
                continue
            slot = self.slots[idx]
            if slot.hinted or slot.skipped_by_user:
                if slot.status != "hidden" and not slot.skipped_by_user and first_unjudged is None:
                    first_unjudged = idx
                continue

            g_status: str = entry["golden_status"]
            reason: Optional[str] = entry["reason"]
            heard: str = entry["heard"]
            forced_kind: Optional[str] = entry["forced_kind"]
            swaps = entry["near_twin_swaps"]
            self_corr: bool = entry["self_corrected"]

            if forced_kind in ("missing", "substituted") or g_status == "wrong":
                if forced_kind == "missing":
                    mismatch_kind = "missing"
                elif forced_kind == "substituted":
                    mismatch_kind = "substituted"
                else:
                    mismatch_kind = "substituted" if heard else "missing"
                # Already committed (red + alert_played) on an earlier chunk: stay red.
                if slot.status in ("error", "missing") and slot.alert_played:
                    self._golden_mismatch_seen.pop(idx, None)
                    continue
                if idx in calm_isolated:
                    # Calm sensitivity: lone misheard word amid correct recitation is
                    # amber without beep. Never red/beep unless a neighbouring error
                    # or missing word forms a real cluster (handled on later syncs).
                    self._golden_mismatch_seen.pop(idx, None)
                    slot.status = "uncertain"
                    slot.layer1_status = "substituted"
                    slot.color = "yellow"
                    slot.actual = heard or None
                    slot.note_ar = "غير متأكد — استمع مجدداً وتأكد من النطق"
                    slot.harakat_reason = None
                    slot.diacritic_diffs = ()
                    continue
                seen_count = self._golden_mismatch_seen.get(idx, 0) + 1
                confirmed_by_following = furthest_correct_idx > idx
                ready_for_red = (
                    (confirmed_by_following and seen_count >= 2)
                    or (self.alert_sensitivity != "calm" and seen_count >= 2)
                    or seen_count >= 4
                )
                if confirm_mismatches and not ready_for_red:
                    # Wait for following words to confirm (or ~3.2 s persistence) before
                    # committing red; show amber without beep in the meantime.
                    self._golden_mismatch_seen[idx] = seen_count
                    slot.status = "uncertain"
                    slot.layer1_status = "pending"
                    slot.color = "yellow"
                    slot.actual = heard or None
                    slot.note_ar = "غير متأكد — جارٍ التأكد من الكلمة"
                    slot.harakat_reason = None
                    slot.diacritic_diffs = ()
                    continue
                self._golden_mismatch_seen.pop(idx, None)
                if mismatch_kind == "missing":
                    slot.status = "missing"
                    slot.layer1_status = "missing"
                    slot.color = "red"
                    slot.actual = None
                    slot.note_ar = "كلمة ناقصة"
                    slot.harakat_reason = None
                    if not slot.alert_played:
                        slot.alert_played = True
                        self.red_decisions.append(
                            {
                                "word_index": idx,
                                "ayah": slot.ref.ayah,
                                "expected": slot.ref.text,
                                "heard": None,
                                "reason": "missing",
                                "tracker_state": {
                                    "pointer": self.pointer,
                                    "furthest_correct": furthest_correct_idx,
                                    "mode": self.mode,
                                    "sensitivity": self.alert_sensitivity,
                                },
                            }
                        )
                        self._record_alert(
                            alerts,
                            reason="missing",
                            word_index=idx,
                            expected=slot.ref.text,
                        )
                else:
                    slot.status = "error"
                    slot.layer1_status = "substituted"
                    slot.color = "red"
                    slot.actual = heard or None
                    slot.note_ar = (
                        "كلمة مُبدَلة — أعد نطقها أو اضغط «تخطي»"
                        if self.mode == "strict"
                        else "كلمة مُبدَلة"
                    )
                    slot.harakat_reason = None
                    if not slot.alert_played:
                        slot.alert_played = True
                        self.red_decisions.append(
                            {
                                "word_index": idx,
                                "ayah": slot.ref.ayah,
                                "expected": slot.ref.text,
                                "heard": heard or None,
                                "reason": "substituted",
                                "tracker_state": {
                                    "pointer": self.pointer,
                                    "furthest_correct": furthest_correct_idx,
                                    "mode": self.mode,
                                    "sensitivity": self.alert_sensitivity,
                                },
                            }
                        )
                        self._record_alert(
                            alerts,
                            reason="substituted",
                            word_index=idx,
                            expected=slot.ref.text,
                            actual=heard or None,
                        )
                continue
            self._golden_mismatch_seen.pop(idx, None)
            if g_status == "correct":
                if self.mode == "strict" and swaps:
                    note_ar, diffs = _near_twin_note_and_diffs(swaps)
                    slot.status = "diacritic_possible"
                    slot.layer1_status = "correct"
                    slot.color = "yellow"
                    slot.actual = heard or slot.ref.text
                    slot.diacritic_diffs = diffs
                    slot.note_ar = note_ar
                    slot.harakat_reason = "near_twin"
                else:
                    was_err = slot.status in ("error", "missing", "uncertain")
                    slot.status = "correct"
                    slot.layer1_status = "correct"
                    slot.color = "green"
                    slot.actual = heard or slot.ref.text
                    slot.diacritic_diffs = ()
                    slot.harakat_reason = None
                    if self_corr or was_err:
                        slot.self_corrected = True
                        slot.note_ar = "صححتها بنفسك"
                    else:
                        slot.note_ar = None
                last_confirmed = idx
            if g_status == "harakat":
                if self.mode == "light":
                    slot.status = "correct"
                    slot.layer1_status = "correct"
                    slot.color = "green"
                    slot.actual = heard or slot.ref.text
                    slot.diacritic_diffs = ()
                    slot.note_ar = None
                    slot.harakat_reason = None
                else:
                    note_ar, diffs = _harakat_note_and_diffs(reason, slot.ref.text)
                    slot.status = "diacritic_possible"
                    slot.layer1_status = "correct"
                    slot.color = "yellow"
                    slot.actual = heard or slot.ref.text
                    slot.diacritic_diffs = diffs
                    slot.note_ar = note_ar
                    slot.harakat_reason = reason or "vowel"
                last_confirmed = idx
            elif g_status not in ("correct", "harakat"):
                if first_unjudged is None:
                    first_unjudged = idx

        # Sync extra words detected from Golden heard phonemes
        for ex in gsess.extras:
            if ex.key not in self._extra_alert_keys:
                self._extra_alert_keys.add(ex.key)
                self.extra_words.append(
                    ExtraWordRecord(
                        before_index=min(total, ex.before_slot_index),
                        text=ex.text,
                        confidence=None,
                        low_confidence=False,
                        ayah=ex.ayah,
                    )
                )
                self._record_alert(
                    alerts,
                    reason="extra",
                    word_index=min(total, ex.before_slot_index),
                    actual=ex.text,
                    key=ex.key,
                )

        # In strict mode, hold pointer on the first unskipped error word
        if self.mode == "strict":
            blocked = next(
                (s.index for s in self.slots if s.status == "error" and not s.skipped_by_user),
                None,
            )
            if blocked is not None:
                self.pointer = blocked
            elif first_unjudged is not None:
                self.pointer = first_unjudged
            else:
                self.pointer = total
        else:
            if first_unjudged is not None:
                self.pointer = first_unjudged
            else:
                self.pointer = total

        if last_confirmed is not None:
            self.last_confirmed_index = last_confirmed
        if not self.recitation_started and (
            self.pointer > 0
            or last_confirmed is not None
            or any(s.status != "hidden" for s in self.slots)
        ):
            self.recitation_started = True
        if gsess.all_readable_finals:
            self.last_spoken_word = gsess.all_readable_finals[-1]
            self.raw_chunks = list(gsess.all_readable_finals)
        elif getattr(gsess, "_pending_partial", ""):
            if hasattr(gsess, "_native") and gsess._native is not None:
                self.last_spoken_word = gsess._native.readable(gsess._pending_partial)
            else:
                self.last_spoken_word = str(gsess._pending_partial)

    async def process_golden_audio_chunk_async(
        self,
        samples: np.ndarray,
        *,
        overlap_seconds: float = 0.0,
        latency_ms: float = 0.0,
    ) -> LiveChunkOutcome:
        """Async variant for mobile Pyodide Golden bridge sessions."""
        if self.finished or self._golden_session is None:
            return self.snapshot(latency_ms=latency_ms)
        skip_samples = max(0, int(round(overlap_seconds * AUDIO_SAMPLE_RATE)))
        if samples is not None and skip_samples < len(samples):
            new_samples = np.ascontiguousarray(samples[skip_samples:], dtype=np.float32)
        else:
            new_samples = np.zeros(0, dtype=np.float32)
        if len(new_samples) > 0:
            await self._golden_session.feed_audio_async(new_samples)
        with self.lock:
            self.updated_at = time.monotonic()
            dur_s = len(new_samples) / float(AUDIO_SAMPLE_RATE)
            if latency_ms > 0:
                self.chunk_latencies_ms.append(latency_ms)
            alerts: list[dict[str, Any]] = []
            prev_pointer = self.pointer
            stall_hit = (
                self._golden_session.check_stall_watchdog()
                if self.recitation_started
                else None
            )
            self._sync_slots_from_golden(alerts)
            if self.recitation_started:
                self.total_duration_seconds += max(0.0, dur_s)
            if stall_hit is not None and not alerts:
                a_i, w_i, rsn = stall_hit
                slot_i = self._golden_session._golden_to_tanzil_slot(a_i, w_i)
                self._record_alert(
                    alerts,
                    reason=rsn,
                    word_index=slot_i,
                    expected=(self.slots[slot_i].ref.text if 0 <= slot_i < len(self.slots) else None),
                    key=f"stall:{a_i}:{w_i}",
                )
            if self.pointer > prev_pointer:
                self._last_progress_wall = self.updated_at
            chunk_text = self.last_spoken_word or ""
            return self.snapshot(
                chunk_text=chunk_text,
                chunk_word_count=len(chunk_text.split()) if chunk_text else 0,
                should_alert=bool(alerts),
                alert_reason=(alerts[-1]["reason"] if alerts else None),
                latency_ms=latency_ms,
                alerts=alerts,
            )

    async def finish_golden_session_async(
        self,
        *,
        similar_index: Optional[SimilarVerseIndex] = None,
    ) -> tuple[ComparisonReport, list[dict[str, Any]]]:
        """Async finish variant for mobile Pyodide Golden bridge sessions."""
        if self._golden_session is None:
            with self.lock:
                alerts = self._collect_final_missing_alerts_locked()
                return self._finalize_report_locked(), alerts
        self._golden_session.mode = self.mode
        if hasattr(self._golden_session, "alert_sensitivity"):
            self._golden_session.alert_sensitivity = self.alert_sensitivity
        await self._golden_session.end_audio_async()
        with self.lock:
            alerts: list[dict[str, Any]] = []
            self._sync_slots_from_golden(alerts)
            hinted_slots = {s.index for s in self.slots if s.hinted}
            report = self._golden_session.build_report(
                similar_index=similar_index,
                hinted_slots=hinted_slots,
            )
            self._golden_similar_slip = report.similar_verse_slip
            self.finished = True
            self.updated_at = time.monotonic()
            for s in self.slots:
                if s.status in ("missing", "error") and not s.alert_played and not s.skipped_by_user and not s.hinted:
                    s.alert_played = True
                    self._record_alert(
                        alerts,
                        reason=("missing" if s.status == "missing" else "substituted"),
                        word_index=s.index,
                        expected=s.ref.text,
                        actual=s.actual,
                    )
            try:
                self._golden_session.close()
            except Exception:  # noqa: BLE001
                pass
            self._golden_session = None
            return report, alerts

    def process_golden_audio_chunk(
        self,
        samples: np.ndarray,
        *,
        overlap_seconds: float = 0.0,
        latency_ms: float = 0.0,
    ) -> LiveChunkOutcome:
        """Feed a live audio chunk directly into the attached streaming Golden session."""
        with self.lock:
            if self.finished or self._golden_session is None:
                return self.snapshot(latency_ms=latency_ms)
            self.updated_at = time.monotonic()
            skip_samples = max(0, int(round(overlap_seconds * AUDIO_SAMPLE_RATE)))
            if samples is not None and skip_samples < len(samples):
                new_samples = np.ascontiguousarray(samples[skip_samples:], dtype=np.float32)
            else:
                new_samples = np.zeros(0, dtype=np.float32)

            dur_s = len(new_samples) / float(AUDIO_SAMPLE_RATE)
            if latency_ms > 0:
                self.chunk_latencies_ms.append(latency_ms)

            alerts: list[dict[str, Any]] = []
            prev_pointer = self.pointer
            if len(new_samples) > 0:
                self._golden_session.feed_audio(new_samples)
            # Stall watchdog: only active once target recitation has actually started
            stall_hit = (
                self._golden_session.check_stall_watchdog()
                if self.recitation_started
                else None
            )
            self._sync_slots_from_golden(alerts)
            if self.recitation_started:
                self.total_duration_seconds += max(0.0, dur_s)
            if stall_hit is not None and not alerts:
                a_i, w_i, rsn = stall_hit
                slot_i = self._golden_session._golden_to_tanzil_slot(a_i, w_i)
                self._record_alert(
                    alerts,
                    reason=rsn,
                    word_index=slot_i,
                    expected=(self.slots[slot_i].ref.text if 0 <= slot_i < len(self.slots) else None),
                    key=f"stall:{a_i}:{w_i}",
                )
            if self.pointer > prev_pointer:
                self._last_progress_wall = self.updated_at

            chunk_text = self.last_spoken_word or ""
            return self.snapshot(
                chunk_text=chunk_text,
                chunk_word_count=len(chunk_text.split()) if chunk_text else 0,
                should_alert=bool(alerts),
                alert_reason=(alerts[-1]["reason"] if alerts else None),
                latency_ms=latency_ms,
                alerts=alerts,
            )

    def finish_golden_session(
        self,
        *,
        similar_index: Optional[SimilarVerseIndex] = None,
    ) -> tuple[ComparisonReport, list[dict[str, Any]]]:
        """End the Golden audio stream, collect final alerts, and build the final report."""
        with self.lock:
            if self._golden_session is None:
                alerts = self._collect_final_missing_alerts_locked()
                return self._finalize_report_locked(), alerts

            self._golden_session.mode = self.mode
            if hasattr(self._golden_session, "alert_sensitivity"):
                self._golden_session.alert_sensitivity = self.alert_sensitivity
            self._golden_session.end_audio()
            alerts: list[dict[str, Any]] = []
            self._sync_slots_from_golden(alerts)
            hinted_slots = {s.index for s in self.slots if s.hinted}
            report = self._golden_session.build_report(
                similar_index=similar_index,
                hinted_slots=hinted_slots,
            )
            self._golden_similar_slip = report.similar_verse_slip
            self.finished = True
            self.updated_at = time.monotonic()
            # Ensure any remaining unalerted missing/substituted words emit a single final alert
            for s in self.slots:
                if s.status in ("missing", "error") and not s.alert_played and not s.skipped_by_user and not s.hinted:
                    s.alert_played = True
                    self._record_alert(
                        alerts,
                        reason=("missing" if s.status == "missing" else "substituted"),
                        word_index=s.index,
                        expected=s.ref.text,
                        actual=s.actual,
                    )
            try:
                self._golden_session.close()
            except Exception:  # noqa: BLE001
                pass
            self._golden_session = None
            return report, alerts

    def check_stall_watchdog(self, now: Optional[float] = None) -> list[dict[str, Any]]:
        """Check if a live session has stalled past `_stall_timeout_s` and resync with one beep."""
        alerts: list[dict[str, Any]] = []
        with self.lock:
            if self.finished or self.pointer >= len(self.slots):
                return alerts
            if self._golden_session is not None:
                hit = self._golden_session.check_stall_watchdog(now=now)
                if hit is not None:
                    self._sync_slots_from_golden(alerts, confirm_mismatches=False)
                return alerts
            ts = time.monotonic() if now is None else now
            if self._has_received_words and (ts - self._last_progress_wall) >= self._stall_timeout_s:
                slot = self.slots[self.pointer]
                if slot.status == "hidden" and not slot.skipped_by_user and not slot.hinted:
                    slot.status = "missing"
                    slot.layer1_status = "missing"
                    slot.color = "red"
                    slot.actual = None
                    slot.note_ar = "كلمة ناقصة"
                    if not slot.alert_played:
                        slot.alert_played = True
                        self._record_alert(
                            alerts,
                            reason="missing",
                            word_index=slot.index,
                            expected=slot.ref.text,
                        )
                    self.pointer = min(len(self.slots), self.pointer + 1)
                    self._last_progress_wall = ts
        return alerts

    def _current_counts(self) -> dict[str, int]:
        counts = {
            "correct": 0,
            "missing": 0,
            "extra": 0,
            "substituted": 0,
            "uncertain": 0,
            "diacritic_possible": 0,
            "hinted": 0,
        }
        for slot in self.slots:
            if slot.status == "correct":
                counts["correct"] += 1
            elif slot.status == "diacritic_possible":
                counts["correct"] += 1
                counts["diacritic_possible"] += 1
            elif slot.status == "hinted":
                counts["hinted"] += 1
            elif slot.status == "uncertain":
                counts["uncertain"] += 1
            elif slot.status == "missing":
                counts["missing"] += 1
            elif slot.status == "error":
                counts["substituted"] += 1
        for ex in self.extra_words:
            if ex.low_confidence:
                counts["uncertain"] += 1
            else:
                counts["extra"] += 1
        return counts

    def snapshot(
        self,
        *,
        chunk_text: str = "",
        chunk_word_count: int = 0,
        should_alert: bool = False,
        alert_reason: Optional[str] = None,
        latency_ms: float = 0.0,
        alerts: Optional[list[dict[str, Any]]] = None,
    ) -> LiveChunkOutcome:
        total = len(self.slots)
        completed = self.pointer >= total
        can_skip = not completed
        can_hint = (not completed) and (not self.slots[self.pointer].hinted)
        alert_list = list(alerts or [])
        return LiveChunkOutcome(
            chunk_text=chunk_text,
            chunk_word_count=chunk_word_count,
            pointer=self.pointer,
            total_words=total,
            completed=completed,
            should_alert=should_alert,
            alert_reason=alert_reason,
            can_skip=can_skip,
            can_hint=can_hint,
            words=[s.to_live_dict(is_pointer=(s.index == self.pointer)) for s in self.slots],
            extra_words=[
                {
                    "before_index": e.before_index,
                    "text": e.text,
                    "confidence": e.confidence,
                    "low_confidence": e.low_confidence,
                    "ayah": e.ayah,
                }
                for e in self.extra_words
            ],
            counts=self._current_counts(),
            latency_ms=latency_ms,
            last_spoken_word=self.last_spoken_word,
            last_confirmed_index=self.last_confirmed_index,
            mode=self.mode,
            alerts=alert_list,
            recitation_started=self.recitation_started,
        )

    @staticmethod
    def _record_alert(
        alerts: list[dict[str, Any]],
        *,
        reason: str,
        word_index: Optional[int] = None,
        expected: Optional[str] = None,
        actual: Optional[str] = None,
        key: Optional[str] = None,
    ) -> None:
        """Append exactly one alert event per newly detected mistake (deduplicated by stable key)."""
        alert_key = key or (f"slot:{word_index}" if word_index is not None else f"alert:{len(alerts)}")
        if any(a.get("key") == alert_key for a in alerts):
            return
        alerts.append(
            {
                "key": alert_key,
                "reason": reason,
                "word_index": word_index,
                "expected": expected,
                "actual": actual,
            }
        )

    def set_mode(self, mode: str) -> LiveChunkOutcome:
        if mode not in ("light", "normal", "strict"):
            raise ValueError("mode must be 'light', 'normal', or 'strict'.")
        with self.lock:
            self.mode = mode
            if self._golden_session is not None:
                self._golden_session.mode = mode
            self.updated_at = time.monotonic()
            return self.snapshot()

    def _mark_slot_matched(
        self,
        slot_idx: int,
        actual_text: str,
        confidence: Optional[float],
        *,
        self_corrected: bool = False,
    ) -> None:
        slot = self.slots[slot_idx]
        low_conf = (confidence is not None) and (confidence < self.confidence_threshold)

        if self.mode == "light":
            diac_diffs: tuple[DiacriticDiff, ...] = ()
        else:
            diac_diffs = tuple(
                compare_word_diacritics(
                    slot.ref.text,
                    actual_text,
                    mode=self.mode,
                    is_ayah_end=slot.ref.is_ayah_end,
                    followed_by_waqf=slot.ref.followed_by_waqf,
                )
            )
        slot.actual = actual_text
        slot.confidence = confidence
        slot.low_confidence = low_conf
        slot.diacritic_diffs = diac_diffs
        slot.skipped_by_user = False

        if slot.hinted:
            slot.status = "hinted"
            slot.layer1_status = "hinted"
            slot.color = "gold"
            slot.note_ar = "تلميح — استعنت بالتلميح لهذه الكلمة"
        elif self_corrected:
            slot.status = "correct"
            slot.layer1_status = "correct"
            slot.color = "green"
            slot.note_ar = "صححتها بنفسك"
            slot.self_corrected = True
        elif low_conf:
            slot.status = "uncertain"
            slot.layer1_status = "correct"
            slot.color = "yellow"
            slot.note_ar = "غير متأكد — استمع مجدداً"
        elif diac_diffs:
            slot.status = "diacritic_possible"
            slot.layer1_status = "correct"
            slot.color = "yellow"
            slot.note_ar = "احتمال خطأ في التشكيل — راجع النطق"
        else:
            slot.status = "correct"
            slot.layer1_status = "correct"
            slot.color = "green"
            slot.note_ar = None
        self.last_confirmed_index = slot_idx
        self._recognized_history.append(
            (slot_idx, normalize_word(slot.ref.text), time.monotonic())
        )
        if len(self._recognized_history) > 32:
            self._recognized_history = self._recognized_history[-32:]

    def _slot_matches_word(self, slot_idx: int, actual_text: str) -> bool:
        """Unified reference/comparison match including accepted Hafs & long-madd variants."""
        if not (0 <= slot_idx < len(self.slots)):
            return False
        slot = self.slots[slot_idx]
        if words_match(slot.ref.text, actual_text):
            return True
        return is_accepted_variant(
            slot.ref.text,
            actual_text,
            is_ayah_end=slot.ref.is_ayah_end,
            is_basmala=(self.surah == 1 and slot.ref.ayah == 1),
        )

    def _is_low_conf_for_slot(
        self,
        slot_idx: int,
        actual_text: str,
        confidence: Optional[float],
    ) -> bool:
        if confidence is None:
            return False
        if 0 <= slot_idx < len(self.slots):
            thr = effective_red_threshold(
                self.slots[slot_idx].ref.text,
                actual_text,
                self.confidence_threshold,
            )
            return confidence < thr
        return confidence < self.confidence_threshold

    def _trim_recovery_prefix(self, incoming: list[ActualWord]) -> list[ActualWord]:
        """Drop already-processed context from a recovery-window transcription.

        When a chunk ends mid-speech we re-transcribe the last ~12s of continuous audio on
        the next request. That transcript can start several words BEFORE the live pointer
        (sometimes with a garbled first token because the window starts mid-word). Align the
        recent already-processed reference slots to the transcript and keep only tokens after
        the last confirmed recent slot. Requiring an exact match on that last slot prevents
        accidentally eating genuinely new words when no context was present.
        """
        if not incoming or self.pointer <= 0:
            return incoming
        recent_start = max(0, self.pointer - 20)
        recent_refs = [self.slots[i].ref for i in range(recent_start, self.pointer)]
        if not recent_refs:
            return incoming
        last_rel = len(recent_refs) - 1
        last_ref = recent_refs[-1]
        # The recovery transcript includes some already-processed context followed by new
        # words. Repeated words (e.g. عَلَيْهِمْ twice in Al-Fatiha 1:7) make a blind global
        # alignment ambiguous: matching the last processed word to a LATER repeat would
        # silently skip genuinely new words. Evaluate candidate occurrences of the last
        # processed word against the incoming prefix and pick the earliest occurrence with
        # the cleanest alignment of all recent processed words.
        cut_idx: Optional[int] = None
        best_penalty: Optional[float] = None
        for j, act in enumerate(incoming):
            if not words_match(last_ref.text, act.text):
                continue
            ops = align_words(recent_refs, incoming[: j + 1])
            matched_last = any(
                op.op == "match"
                and last_rel in op.expected_indices
                and j in op.actual_indices
                for op in ops
            )
            if not matched_last:
                continue
            penalty = sum(1.0 for op in ops if op.op != "match")
            if best_penalty is None or penalty < best_penalty:
                best_penalty = penalty
                cut_idx = j + 1
        if cut_idx is not None and 0 < cut_idx <= len(incoming):
            return incoming[cut_idx:]
        return incoming

    def _deduplicate_overlap_and_self_correct(self, incoming: list[ActualWord]) -> list[ActualWord]:
        """Deduplicate boundary words from overlapping audio chunks and forgive immediate
        self-correction or brief 1-2 word repetition of already-recited words."""
        if not incoming:
            return incoming

        # 1. Check exact boundary overlap against previous chunk's trailing 1..4 words
        #    (Only strip overlap when the overlapping words correspond to already-processed text,
        #    never stripping genuine matches for the upcoming pointer!)
        if self._prev_chunk_tail and self.pointer > 0:
            max_ov = min(4, len(self._prev_chunk_tail), len(incoming))
            for k in range(max_ov, 0, -1):
                tail_slice = self._prev_chunk_tail[-k:]
                head_slice = incoming[:k]
                if all(words_match(t, h.text) for t, h in zip(tail_slice, head_slice)):
                    # Verify this head isn't actually matching the NEW expected words at pointer
                    ptr_matches_head = (
                        self.pointer + k <= len(self.slots)
                        and all(
                            words_match(self.slots[self.pointer + j].ref.text, head_slice[j].text)
                            for j in range(k)
                        )
                    )
                    if not ptr_matches_head:
                        incoming = incoming[k:]
                        break

        if not incoming:
            return incoming

        # 1b. Repeated wrong pronunciation of the same word: never let a stubborn wrong
        #     attempt spill onto the NEXT expected word (no pointer jump / extra beep).
        if self.pointer > 0:
            cur_expected = (
                self.slots[self.pointer].ref.text if self.pointer < len(self.slots) else None
            )
            first_text = incoming[0].text
            if cur_expected is None or not words_match(cur_expected, first_text):
                lookback_start = max(0, self.pointer - 3)
                for idx in range(self.pointer - 1, lookback_start - 1, -1):
                    slot = self.slots[idx]
                    if (
                        slot.status in ("error", "missing")
                        and not slot.skipped_by_user
                        and slot.actual
                        and words_match(slot.actual, first_text)
                    ):
                        while incoming and words_match(slot.actual, incoming[0].text):
                            incoming = incoming[1:]
                        break

        if not incoming:
            return incoming

        # 2. Immediate self-correction forgiveness: if a recently-errored word right before pointer
        #    is now recited correctly at the start of this chunk, heal it to green (unpenalized)!
        if self.pointer > 0:
            lookback_start = max(0, self.pointer - 3)
            for idx in range(lookback_start, self.pointer):
                slot = self.slots[idx]
                if slot.status in ("error", "missing") and not slot.skipped_by_user and words_match(slot.ref.text, incoming[0].text):
                    self._mark_slot_matched(idx, incoming[0].text, incoming[0].confidence, self_corrected=True)
                    incoming = incoming[1:]
                    # Also strip any immediately following already-confirmed recap words up to pointer
                    cur = idx + 1
                    while incoming and cur < self.pointer and words_match(self.slots[cur].ref.text, incoming[0].text):
                        if self.slots[cur].status in ("error", "missing") and not self.slots[cur].skipped_by_user:
                            self._mark_slot_matched(cur, incoming[0].text, incoming[0].confidence, self_corrected=True)
                        incoming = incoming[1:]
                        cur += 1
                    break

        if not incoming:
            return incoming

        # 3. Natural recap right before pointer (e.g. restarting an ayah up to 6 words back)
        if self.pointer > 0 and self.pointer < len(self.slots):
            max_back = min(6, self.pointer)
            for back in range(max_back, 0, -1):
                if (
                    len(incoming) > back
                    and all(
                        words_match(self.slots[self.pointer - back + b].ref.text, incoming[b].text)
                        or is_accepted_variant(self.slots[self.pointer - back + b].ref.text, incoming[b].text)
                        for b in range(back)
                    )
                    and (
                        words_match(self.slots[self.pointer].ref.text, incoming[back].text)
                        or is_accepted_variant(self.slots[self.pointer].ref.text, incoming[back].text)
                    )
                ):
                    incoming = incoming[back:]
                    break

        # 4. Waqf/Ibtida pause & resume tolerance: repeating the last 1-2 already-recited words
        #    to reconnect after a pause is natural — never extra, never penalized, in all modes.
        #    Skip when a pending mismatch is active so next-ayah words (e.g. اللَّهُ الصَّمَدُ)
        #    are not mistakenly stripped as a pause-repeat of an earlier word.
        if self.pointer > 0 and incoming and self._pending is None:
            for back in (2, 1):
                if self.pointer >= back and len(incoming) >= back:
                    if all(
                        words_match(self.slots[self.pointer - back + b].ref.text, incoming[b].text)
                        or is_accepted_variant(self.slots[self.pointer - back + b].ref.text, incoming[b].text)
                        for b in range(back)
                    ):
                        incoming = incoming[back:]
                        break

        return incoming

    def find_lost_recovery_ayah(
        self,
        incoming: list[ActualWord],
        *,
        min_match_words: int = 2,
    ) -> Optional[dict[str, Any]]:
        """When alignment diverges or reciter resumes elsewhere, search expected passage.

        Returns a gentle prompt («هل تبدأ من آية X؟») instead of marking every
        subsequent word wrong.
        """
        if len(incoming) < min_match_words or len(self.slots) < min_match_words:
            return None
        for idx in range(len(self.slots) - min_match_words + 1):
            if abs(idx - self.pointer) <= 1:
                continue
            matched = True
            for k in range(min_match_words):
                exp = self.slots[idx + k].ref.text
                act = incoming[k].text
                if not (words_match(exp, act) or is_accepted_variant(exp, act)):
                    matched = False
                    break
            if matched:
                ayah_num = self.slots[idx].ref.ayah
                return {
                    "suggested_ayah": ayah_num,
                    "suggested_index": idx,
                    "prompt_ar": f"هل تبدأ من آية {ayah_num}؟",
                }
        return None

    def _process_strict_chunk(
        self,
        incoming: list[ActualWord],
        alerts: list[dict[str, Any]],
    ) -> None:
        """Strict mode (صارم): holds pointer on any wrong word until corrected or skipped."""
        total = len(self.slots)
        i = 0

        while i < len(incoming):
            w = incoming[i]
            low_conf = (w.confidence is not None) and (w.confidence < self.confidence_threshold)

            if self.pointer >= total:
                self.extra_words.append(
                    ExtraWordRecord(total, w.text, w.confidence, low_conf, self.end_ayah)
                )
                if not low_conf:
                    key = f"extra:{total}:{w.text}"
                    if key not in self._extra_alert_keys:
                        self._extra_alert_keys.add(key)
                        self._record_alert(alerts, reason="extra", word_index=total, actual=w.text, key=key)
                i += 1
                continue

            cur_slot = self.slots[self.pointer]

            if words_match(cur_slot.ref.text, w.text):
                was_error = cur_slot.status in ("error", "missing") and not cur_slot.skipped_by_user
                self._mark_slot_matched(
                    self.pointer,
                    w.text,
                    w.confidence,
                    self_corrected=was_error,
                )
                self.pointer += 1
                i += 1
                continue

            if i + 1 < len(incoming) and _pair_matches_single(w.text, incoming[i + 1].text, cur_slot.ref.text):
                confs = [c for c in (w.confidence, incoming[i + 1].confidence) if c is not None]
                self._mark_slot_matched(self.pointer, f"{w.text} {incoming[i + 1].text}", round(min(confs), 4) if confs else None)
                self.pointer += 1
                i += 2
                continue

            if self.pointer + 1 < total and _pair_matches_single(
                cur_slot.ref.text, self.slots[self.pointer + 1].ref.text, w.text
            ):
                self._mark_slot_matched(self.pointer, w.text, w.confidence)
                self._mark_slot_matched(self.pointer + 1, w.text, w.confidence)
                self.pointer += 2
                i += 1
                continue

            if low_conf:
                if cur_slot.status not in ("error", "hinted"):
                    cur_slot.status = "uncertain"
                    cur_slot.layer1_status = "substituted"
                    cur_slot.color = "yellow"
                    cur_slot.actual = w.text
                    cur_slot.confidence = w.confidence
                    cur_slot.low_confidence = True
                    cur_slot.note_ar = "غير متأكد — استمع مجدداً"
                i += 1
                continue

            # In strict mode, if NOT yet blocked on an error, allow skipping lookahead when user skipped a word cleanly
            if cur_slot.status != "error":
                max_k = min(total, self.pointer + 5)
                skip_target: Optional[int] = None
                for k in range(self.pointer + 1, max_k):
                    if not words_match(self.slots[k].ref.text, w.text):
                        continue
                    if (
                        (i + 1 < len(incoming) and k + 1 < total and words_match(self.slots[k + 1].ref.text, incoming[i + 1].text))
                        or (k == self.pointer + 1 and (i == len(incoming) - 1 or k == total - 1) and (len(self.slots[k].ref.norm) >= 3 or k == total - 1))
                    ):
                        skip_target = k
                        break
                if skip_target is not None:
                    for missed_idx in range(self.pointer, skip_target):
                        mslot = self.slots[missed_idx]
                        if mslot.status in ("uncertain", "hinted", "error"):
                            continue
                        mslot.status = "missing"
                        mslot.layer1_status = "missing"
                        mslot.color = "red"
                        mslot.actual = None
                        mslot.note_ar = "كلمة ناقصة"
                        if not mslot.alert_played:
                            mslot.alert_played = True
                            self._record_alert(
                                alerts,
                                reason="missing",
                                word_index=mslot.index,
                                expected=mslot.ref.text,
                            )
                    self.pointer = skip_target
                    continue

            # Wrong word in strict mode: underline red, alert ONCE, and LOCK pointer!
            if not cur_slot.hinted:
                cur_slot.status = "error"
                cur_slot.layer1_status = "substituted"
                cur_slot.color = "red"
                cur_slot.actual = w.text
                cur_slot.confidence = w.confidence
                cur_slot.low_confidence = False
                cur_slot.note_ar = "كلمة مُبدَلة — أعد نطقها أو اضغط «تخطي»"
                if not cur_slot.alert_played:
                    cur_slot.alert_played = True
                    self._record_alert(
                        alerts,
                        reason="substituted",
                        word_index=cur_slot.index,
                        expected=cur_slot.ref.text,
                        actual=w.text,
                    )
            i += 1

    def _detect_and_apply_repetition(self, incoming: list[ActualWord]) -> list[ActualWord]:
        """P0-3: Detect word repetition (within last 5-8 recognized words) and ayah restart
        (2-3 words from ayah start) without penalty, while never misreading natural repeated
        words in the Quranic text itself as repetition."""
        total = len(self.slots)
        if not incoming or self.pointer <= 0:
            return incoming

        # Never treat as repetition if the incoming word matches the current expected slot
        # (handles natural repeated words / refrains in Quranic text).
        if self.pointer < total and self._slot_matches_word(self.pointer, incoming[0].text):
            return incoming

        # 1. Ayah restart (2-3 words from start of current or previous ayah)
        if len(incoming) >= 2:
            cur_ayah = self.ref_words[min(self.pointer, total - 1)].ayah
            ayah_starts: list[int] = []
            for idx in range(self.pointer - 1, -1, -1):
                if self.ref_words[idx].ayah < cur_ayah - 1:
                    break
                if idx == 0 or self.ref_words[idx].ayah != self.ref_words[idx - 1].ayah:
                    ayah_starts.append(idx)
            check_len = min(3, len(incoming))
            for a_start in ayah_starts:
                if a_start + check_len <= total and all(
                    self._slot_matches_word(a_start + k, incoming[k].text)
                    for k in range(check_len)
                ):
                    self._pending = None
                    self.pointer = a_start
                    return incoming

        # 2. Recent recognized-word repetition (last 5-8 recognized words)
        recent = self._recognized_history[-8:]
        for hist_idx, _norm, _ts in reversed(recent):
            if hist_idx >= self.pointer:
                continue
            if not self._slot_matches_word(hist_idx, incoming[0].text):
                continue
            # Single repeated word OR mid-ayah restart continuing from hist_idx
            if len(incoming) == 1 or (
                hist_idx + 1 < total and self._slot_matches_word(hist_idx + 1, incoming[1].text)
            ):
                self._pending = None
                self.pointer = hist_idx
                return incoming

        return incoming

    def _commit_substitution_slot(
        self,
        slot_idx: int,
        word: ActualWord,
        alerts: list[dict[str, Any]],
    ) -> None:
        """Commit a confirmed substitution at `slot_idx` respecting variants and per-pair thresholds."""
        if not (0 <= slot_idx < len(self.slots)):
            return
        slot = self.slots[slot_idx]
        if self._slot_matches_word(slot_idx, word.text):
            self._mark_slot_matched(slot_idx, word.text, word.confidence)
            return
        low_conf = self._is_low_conf_for_slot(slot_idx, word.text, word.confidence)
        if low_conf:
            if slot.status not in ("error", "hinted"):
                slot.status = "uncertain"
                slot.layer1_status = "substituted"
                slot.color = "yellow"
                slot.actual = word.text
                slot.confidence = word.confidence
                slot.low_confidence = True
                slot.note_ar = "غير متأكد — استمع مجدداً"
        elif not slot.hinted:
            slot.status = "error"
            slot.layer1_status = "substituted"
            slot.color = "red"
            slot.actual = word.text
            slot.confidence = word.confidence
            slot.low_confidence = False
            slot.note_ar = "كلمة مُبدَلة"
            if not slot.alert_played:
                slot.alert_played = True
                self._record_alert(
                    alerts,
                    reason="substituted",
                    word_index=slot.index,
                    expected=slot.ref.text,
                    actual=word.text,
                )

    def _commit_missing_slot(
        self,
        slot_idx: int,
        alerts: list[dict[str, Any]],
    ) -> None:
        if not (0 <= slot_idx < len(self.slots)):
            return
        slot = self.slots[slot_idx]
        if slot.status in ("uncertain", "hinted", "error"):
            return
        slot.status = "missing"
        slot.layer1_status = "missing"
        slot.color = "red"
        slot.actual = None
        slot.note_ar = "كلمة ناقصة"
        if not slot.alert_played:
            slot.alert_played = True
            self._record_alert(
                alerts,
                reason="missing",
                word_index=slot.index,
                expected=slot.ref.text,
            )

    def _try_resolve_pending(
        self,
        incoming: list[ActualWord],
        alerts: list[dict[str, Any]],
        now: float,
    ) -> list[ActualWord]:
        """P0-1 & P1-4: Resolve an active pending mismatch using incoming words or time window."""
        if self._pending is None:
            return incoming

        p = self._pending
        p_idx = p.slot_index
        total = len(self.slots)

        # P1-4: Self-correction within 1-2 words / ~1.5s window -> green «صححتها بنفسك», NO red, NO beep
        in_sc_window = (
            len(p.spoken_words) <= 2
            and (now - p.created_at) <= self.self_correction_window_s
        )
        if in_sc_window and incoming and self._slot_matches_word(p_idx, incoming[0].text):
            self._mark_slot_matched(
                p_idx,
                incoming[0].text,
                incoming[0].confidence,
                self_corrected=True,
            )
            self.pointer = min(total, p_idx + 1)
            self._pending = None
            return incoming[1:]

        combined = list(p.spoken_words) + list(incoming)
        need = self.confirm_words_needed

        # Hypothesis 1: Substitution at p_idx (combined[1:] matches slots[p_idx+1:])
        avail_after = len(combined) - 1
        req_sub = 1 if (p_idx + 1 >= total - 1 or self.slots[p_idx].ref.is_ayah_end) else need
        if avail_after >= req_sub and p_idx + 1 + req_sub <= total:
            if all(
                self._slot_matches_word(p_idx + 1 + k, combined[1 + k].text)
                for k in range(req_sub)
            ):
                self._commit_substitution_slot(p_idx, combined[0], alerts)
                self._pending = None
                self.pointer = min(total, p_idx + 1)
                return combined[1:]

        # Hypothesis 2: Skip / missing 1-2 words at p_idx (combined[0:] matches slots[p_idx+skip:])
        for skip in (1, 2):
            req_skip = 1 if (p_idx + skip >= total - 1) else need
            if len(combined) >= req_skip and p_idx + skip + req_skip <= total:
                if all(
                    self._slot_matches_word(p_idx + skip + k, combined[k].text)
                    for k in range(req_skip)
                ):
                    for m_i in range(p_idx, p_idx + skip):
                        self._commit_missing_slot(m_i, alerts)
                    self._pending = None
                    self.pointer = min(total, p_idx + skip)
                    return combined

        # Hypothesis 3: Insertion / extra word before p_idx (combined[1:] matches slots[p_idx:])
        if avail_after >= need and p_idx + need <= total:
            if all(
                self._slot_matches_word(p_idx + k, combined[1 + k].text)
                for k in range(need)
            ):
                if in_sc_window:
                    # Within self-correction window, repeating the right word after a slip is self-correction
                    self._mark_slot_matched(
                        p_idx,
                        combined[1].text,
                        combined[1].confidence,
                        self_corrected=True,
                    )
                    self._pending = None
                    self.pointer = min(total, p_idx + 1)
                    return combined[2:]
                w0 = combined[0]
                low_c = (w0.confidence is not None) and (w0.confidence < self.confidence_threshold)
                self.extra_words.append(
                    ExtraWordRecord(
                        before_index=p_idx,
                        text=w0.text,
                        confidence=w0.confidence,
                        low_confidence=low_c,
                        ayah=self.slots[p_idx].ref.ayah,
                    )
                )
                if not low_c:
                    key = f"extra:{p_idx}:{w0.text}"
                    if key not in self._extra_alert_keys:
                        self._extra_alert_keys.add(key)
                        self._record_alert(alerts, reason="extra", word_index=p_idx, actual=w0.text, key=key)
                self._pending = None
                self.pointer = p_idx
                return combined[1:]

        # Not yet confirmed: keep pending if < 3 words and still inside settle window
        if len(combined) < 3 and (now - p.created_at) < self.self_correction_window_s:
            p.spoken_words = combined
            return []

        # Settled / 3+ words accumulated: commit via DP from p_idx
        self._pending = None
        self.pointer = p_idx
        self._commit_dp_alignment(combined, alerts)
        return []

    def _flush_pending_locked(self, alerts: list[dict[str, Any]]) -> None:
        """Flush any unconfirmed pending mismatch at session end."""
        if self._pending is None:
            return
        p = self._pending
        self._pending = None
        self.pointer = p.slot_index
        self._commit_dp_alignment(p.spoken_words, alerts)

    def _process_flowing_dp_chunk(
        self,
        incoming: list[ActualWord],
        alerts: list[dict[str, Any]],
    ) -> None:
        """Non-blocking pending-hypothesis + DP window aligner for 'light' & 'normal' modes.

        - P0-1: Mismatches create pending hypotheses; committed only when next 2-3 words
          confirm (or window settles), preventing cascades and resyncing within 2-3 words.
        - P0-2: Unified normalization + accepted variants + per-pair near-letter thresholds.
        - P0-3: Recent-word & ayah-restart repetition without penalty.
        - P1-4: Self-correction within 1-2 words / ~1.5s heals as «صححتها بنفسك» with no red/beep.
        """
        total = len(self.slots)
        now = self.updated_at

        if self.pointer >= total and self._pending is None:
            for w in incoming:
                low_conf = (w.confidence is not None) and (w.confidence < self.confidence_threshold)
                self.extra_words.append(ExtraWordRecord(total, w.text, w.confidence, low_conf, self.end_ayah))
                if not low_conf:
                    key = f"extra:{total}:{w.text}"
                    if key not in self._extra_alert_keys:
                        self._extra_alert_keys.add(key)
                        self._record_alert(alerts, reason="extra", word_index=total, actual=w.text, key=key)
            return

        # 0. P0-1 / P1-4: Resolve any active pending mismatch first so next-ayah
        #    confirming words are never misread as repetition of an earlier word.
        if self._pending is not None:
            incoming = self._try_resolve_pending(incoming, alerts, now)
            if not incoming:
                return

        # 1. P0-3: Repetition & ayah-restart detection
        incoming = self._detect_and_apply_repetition(incoming)
        if not incoming:
            return

        # 2. Consume leading exact/variant matches immediately (instant green reveal)
        idx = 0
        while idx < len(incoming) and self.pointer < total:
            if self._slot_matches_word(self.pointer, incoming[idx].text):
                self._mark_slot_matched(self.pointer, incoming[idx].text, incoming[idx].confidence)
                self.pointer += 1
                idx += 1
            elif (
                idx + 1 < len(incoming)
                and _pair_matches_single(incoming[idx].text, incoming[idx + 1].text, self.slots[self.pointer].ref.text)
            ):
                confs = [c for c in (incoming[idx].confidence, incoming[idx + 1].confidence) if c is not None]
                self._mark_slot_matched(
                    self.pointer,
                    f"{incoming[idx].text} {incoming[idx + 1].text}",
                    round(min(confs), 4) if confs else None,
                )
                self.pointer += 1
                idx += 2
            elif (
                self.pointer + 1 < total
                and _pair_matches_single(
                    self.slots[self.pointer].ref.text,
                    self.slots[self.pointer + 1].ref.text,
                    incoming[idx].text,
                )
            ):
                self._mark_slot_matched(self.pointer, incoming[idx].text, incoming[idx].confidence)
                self._mark_slot_matched(self.pointer + 1, incoming[idx].text, incoming[idx].confidence)
                self.pointer += 2
                idx += 1
            else:
                break

        remaining = incoming[idx:]
        if not remaining:
            return

        if self.pointer >= total:
            for w in remaining:
                low_conf = (w.confidence is not None) and (w.confidence < self.confidence_threshold)
                self.extra_words.append(ExtraWordRecord(total, w.text, w.confidence, low_conf, self.end_ayah))
                if not low_conf:
                    key = f"extra:{total}:{w.text}"
                    if key not in self._extra_alert_keys:
                        self._extra_alert_keys.add(key)
                        self._record_alert(alerts, reason="extra", word_index=total, actual=w.text, key=key)
            return

        # 3. Same-chunk immediate self-correction (P1-4): [wrong, correct_same_word, ...]
        if len(remaining) >= 2 and self._slot_matches_word(self.pointer, remaining[1].text):
            self._mark_slot_matched(
                self.pointer,
                remaining[1].text,
                remaining[1].confidence,
                self_corrected=True,
            )
            self.pointer += 1
            if len(remaining) > 2:
                self._process_flowing_dp_chunk(remaining[2:], alerts)
            return

        # 3b. Immediate silent amber for low-confidence single mismatch (never red, never beeps)
        if (
            len(remaining) == 1
            and remaining[0].confidence is not None
            and self._is_low_conf_for_slot(self.pointer, remaining[0].text, remaining[0].confidence)
        ):
            self._commit_substitution_slot(self.pointer, remaining[0], alerts)
            self.pointer += 1
            return

        # 3c. Confirmed skip at the very end of the passage (no more words can follow)
        if (
            len(remaining) == 1
            and self.pointer + 1 == total - 1
            and self._slot_matches_word(self.pointer + 1, remaining[0].text)
        ):
            self._commit_missing_slot(self.pointer, alerts)
            self._mark_slot_matched(self.pointer + 1, remaining[0].text, remaining[0].confidence)
            self.pointer = total
            return

        # 4. P0-1: If fewer than 3 words remain after a mismatch, buffer as pending hypothesis
        #    (no red, no beep until next 2-3 words confirm or window settles).
        if len(remaining) < 3:
            self._pending = PendingMismatch(
                slot_index=self.pointer,
                spoken_words=list(remaining),
                created_at=now,
                ayah=self.slots[self.pointer].ref.ayah,
            )
            return

        # 5. 3+ words available: commit via DP alignment
        self._commit_dp_alignment(remaining, alerts)

    def _commit_dp_alignment(
        self,
        incoming: list[ActualWord],
        alerts: list[dict[str, Any]],
    ) -> None:
        """Globally-optimal DP window aligner with +2 ayah resync and per-pair thresholds."""
        total = len(self.slots)
        if not incoming or self.pointer >= total:
            return

        # Find the best prefix of ref_words[pointer : window_end] that aligns with `incoming`.
        # We run DP on a generous lookahead window, then trim trailing unconsumed `missing` ops
        # so words the user simply hasn't reached yet remain `hidden`!
        window_size = min(total - self.pointer, len(incoming) + 6)
        window_refs = self.ref_words[self.pointer : self.pointer + window_size]

        # Try exact prefix lengths of window_refs from max(1, len(incoming)-2) up to window_size
        # and choose the globally minimum-cost alignment (so we never drop words unnecessarily
        # and never force-eat unreached words!).
        best_ops = None
        best_cost = 1e9
        best_matches = -1

        min_len = min(window_size, max(1, len(incoming) - 2))
        for cand_len in range(min_len, window_size + 1):
            sub_refs = window_refs[:cand_len]
            ops = align_words(sub_refs, incoming)
            # Trim trailing missing ops (words not yet reached at end of chunk)
            while ops and ops[-1].op == "missing":
                ops.pop()
            if not ops:
                continue
            matches = sum(1 for o in ops if o.op == "match")
            missing_n = sum(1 for o in ops if o.op == "missing")
            subs_n = sum(1 for o in ops if o.op == "substitute")
            extra_n = sum(1 for o in ops if o.op == "extra")
            # Score: strongly reward matches; prefer substituting the next expected word
            # over labeling it as a trailing extra word when alignment length is ambiguous.
            cost = (missing_n * 1.15) + (subs_n * 1.0) + (extra_n * 1.25) - (matches * 0.35)
            if (cost < best_cost - 1e-6) or (abs(cost - best_cost) <= 1e-6 and matches > best_matches):
                best_cost = cost
                best_matches = matches
                best_ops = ops

        # Continuous non-cascading lookahead resync across next 2 ayat:
        # If local alignment found few matches, search ahead up to +2 ayat for a clean 2+ word
        # anchor. If found, mark skipped words once as missing and resync pointer there so
        # subsequent correct words stay green instead of cascading red.
        if len(incoming) >= 2 and best_matches < max(2, len(incoming) // 2):
            cur_ayah = self.ref_words[self.pointer].ayah
            lookahead_end = self.pointer
            while lookahead_end < total and self.ref_words[lookahead_end].ayah <= cur_ayah + 2:
                lookahead_end += 1
            anchor_len = min(3, len(incoming))
            found_jump: Optional[int] = None
            for cand in range(self.pointer + 1, max(self.pointer + 1, lookahead_end - anchor_len + 1)):
                if all(
                    words_match(self.ref_words[cand + k].text, incoming[k].text)
                    for k in range(anchor_len)
                ):
                    found_jump = cand
                    break
            if found_jump is not None:
                for skip_i in range(self.pointer, found_jump):
                    s = self.slots[skip_i]
                    if s.status == "hidden" and not s.hinted and not s.skipped_by_user:
                        s.status = "missing"
                        s.layer1_status = "missing"
                        s.color = "red"
                        s.note_ar = "كلمة ناقصة"
                        if skip_i == self.pointer and not s.alert_played:
                            s.alert_played = True
                            self._record_alert(alerts, reason="missing", word_index=skip_i, expected=s.ref.text)
                self.pointer = found_jump
                window_size = min(total - self.pointer, len(incoming) + 6)
                window_refs = self.ref_words[self.pointer : self.pointer + window_size]
                best_ops = align_words(window_refs[: min(window_size, len(incoming))], incoming)
                while best_ops and best_ops[-1].op == "missing":
                    best_ops.pop()

        if not best_ops:
            return

        base = self.pointer
        max_consumed_rel = -1

        # Detect immediate same-chunk self-correction: a wrong word inserted right before the
        # correctly repeated expected word. It still beeps once at detection, then turns green
        # with «صححتها بنفسك» instead of becoming a permanent extra-word error.
        self_correct_pre: dict[int, ActualWord] = {}
        used_extra_ops: set[int] = set()
        for op_i, op in enumerate(best_ops):
            if op.op != "extra" or len(op.actual_indices) != 1 or op_i + 1 >= len(best_ops):
                continue
            nxt = best_ops[op_i + 1]
            if nxt.op != "match" or len(nxt.expected_indices) != 1 or len(nxt.actual_indices) != 1:
                continue
            wrong_word = incoming[op.actual_indices[0]]
            wrong_low_conf = (
                wrong_word.confidence is not None
                and wrong_word.confidence < self.confidence_threshold
            )
            if wrong_low_conf:
                continue
            slot_idx = base + nxt.expected_indices[0]
            if slot_idx >= total:
                continue
            slot = self.slots[slot_idx]
            if slot.hinted or slot.skipped_by_user or slot.status != "hidden":
                continue
            self_correct_pre[slot_idx] = wrong_word
            used_extra_ops.add(op_i)

        for op_i, op in enumerate(best_ops):
            exp_rel = op.expected_indices
            act_idxs = op.actual_indices
            act_slice = [incoming[j] for j in act_idxs]
            act_str = " ".join(w.text for w in act_slice) if act_slice else None
            confs = [w.confidence for w in act_slice if w.confidence is not None]
            word_conf = round(min(confs), 4) if confs else None
            low_conf = (word_conf is not None) and (word_conf < self.confidence_threshold)

            if op.op == "match":
                for r_i in exp_rel:
                    slot_idx = base + r_i
                    wrong_word = self_correct_pre.pop(slot_idx, None)
                    if wrong_word is not None and not self.slots[slot_idx].hinted:
                        self._mark_slot_matched(
                            slot_idx,
                            act_str or "",
                            word_conf,
                            self_corrected=True,
                        )
                    else:
                        self._mark_slot_matched(slot_idx, act_str or "", word_conf)
                    max_consumed_rel = max(max_consumed_rel, r_i)

            elif op.op == "missing":
                for r_i in exp_rel:
                    slot = self.slots[base + r_i]
                    if slot.status in ("uncertain", "hinted", "error"):
                        max_consumed_rel = max(max_consumed_rel, r_i)
                        continue
                    slot.status = "missing"
                    slot.layer1_status = "missing"
                    slot.color = "red"
                    slot.actual = None
                    slot.note_ar = "كلمة ناقصة"
                    if not slot.alert_played:
                        slot.alert_played = True
                        self._record_alert(
                            alerts,
                            reason="missing",
                            word_index=slot.index,
                            expected=slot.ref.text,
                        )
                    max_consumed_rel = max(max_consumed_rel, r_i)

            elif op.op == "substitute":
                for r_i in exp_rel:
                    slot_idx = base + r_i
                    slot = self.slots[slot_idx]
                    if act_str and self._slot_matches_word(slot_idx, act_str):
                        self._mark_slot_matched(slot_idx, act_str, word_conf)
                        max_consumed_rel = max(max_consumed_rel, r_i)
                        continue
                    slot_low_conf = self._is_low_conf_for_slot(slot_idx, act_str or "", word_conf)
                    if slot_low_conf:
                        if slot.status not in ("error", "hinted"):
                            slot.status = "uncertain"
                            slot.layer1_status = "substituted"
                            slot.color = "yellow"
                            slot.actual = act_str
                            slot.confidence = word_conf
                            slot.low_confidence = True
                            slot.note_ar = "غير متأكد — استمع مجدداً"
                    else:
                        if not slot.hinted:
                            slot.status = "error"
                            slot.layer1_status = "substituted"
                            slot.color = "red"
                            slot.actual = act_str
                            slot.confidence = word_conf
                            slot.low_confidence = False
                            slot.note_ar = "كلمة مُبدَلة"
                            if not slot.alert_played:
                                slot.alert_played = True
                                self._record_alert(
                                    alerts,
                                    reason="substituted",
                                    word_index=slot.index,
                                    expected=slot.ref.text,
                                    actual=act_str,
                                )
                    max_consumed_rel = max(max_consumed_rel, r_i)

            elif op.op == "extra":
                if op_i in used_extra_ops:
                    continue
                pos = base + max_consumed_rel + 1
                self.extra_words.append(
                    ExtraWordRecord(
                        before_index=min(total, pos),
                        text=act_str or "",
                        confidence=word_conf,
                        low_confidence=low_conf,
                        ayah=self.slots[min(total - 1, pos)].ref.ayah if total > 0 else self.end_ayah,
                    )
                )
                if not low_conf:
                    key = f"extra:{pos}:{act_str or ''}"
                    if key not in self._extra_alert_keys:
                        self._extra_alert_keys.add(key)
                        self._record_alert(
                            alerts,
                            reason="extra",
                            word_index=pos,
                            actual=act_str,
                            key=key,
                        )

        if max_consumed_rel >= 0:
            self.pointer = min(total, base + max_consumed_rel + 1)

    def process_chunk_words(
        self,
        transcribed_words: list[TranscribedWord],
        *,
        duration_seconds: float = 0.0,
        latency_ms: float = 0.0,
        ends_mid_speech: bool = False,
        is_recovery: bool = False,
    ) -> LiveChunkOutcome:
        """Align a new blind-transcribed chunk progressively from the current pointer.

        ``ends_mid_speech`` tells the engine that the audio chunk was force-cut while the
        reciter was still speaking (e.g. during a long madd). In that case the final ASR
        token is often a truncated fragment (الضَّالَّا instead of الضَّالِّينَ), so it is
        deferred to the next chunk, which arrives as a continuous recovery window.
        """
        with self.lock:
            if self.finished:
                return self.snapshot(latency_ms=latency_ms)
            self.updated_at = time.monotonic()
            self.total_duration_seconds += max(0.0, float(duration_seconds))
            if latency_ms > 0:
                self.chunk_latencies_ms.append(latency_ms)

            incoming: list[ActualWord] = []
            for tw in transcribed_words:
                for part in tokenize_plain_text(tw.text):
                    incoming.append(
                        ActualWord(
                            text=part,
                            confidence=tw.confidence,
                            min_token_prob=tw.min_token_prob,
                        )
                    )

            chunk_text = " ".join(w.text for w in incoming)
            if not incoming:
                # Keep recovery pending if a recovery pass failed to transcribe anything.
                if not is_recovery:
                    self.awaiting_recovery = bool(ends_mid_speech)
                return self.snapshot(
                    chunk_text="",
                    chunk_word_count=0,
                    should_alert=False,
                    alert_reason=None,
                    latency_ms=latency_ms,
                )

            raw_incoming_tail = [w.text for w in incoming[-4:]]
            self.last_spoken_word = incoming[-1].text

            # 1. Ignore Isti'adha (short/long variants) & optional Basmala prefixes at session
            #    start OR when repeated mid-session before restarting an ayah/surah.
            #    Pointer waits for the first expected word (no wrong/extra, no beep, no score loss).
            allow_strip_basmala = (
                self.surah != 9
                and not (
                    self.surah == 1
                    and self.start_ayah == 1
                    and self.start_word_offset == 0
                    and self.pointer == 0
                )
            )
            incoming, did_istiadha, did_basmala = strip_istiadha_basmala_prefixes(
                incoming,
                allow_basmala=allow_strip_basmala,
            )
            if did_istiadha:
                self.stripped_istiadha = True
            if (
                did_basmala
                and not self._has_received_words
                and self.start_ayah == 1
                and self.surah != 1
                and self.surah != 9
                and self.ayat[0].bismillah
            ):
                self.leading_basmala = "recited"
            self._has_received_words = True

            # 2. Recovery context cleanup + defer a possibly truncated trailing token
            #    from a mid-speech force cut so long-madd word endings never cause false beeps.
            if is_recovery:
                incoming = self._trim_recovery_prefix(incoming)
            if ends_mid_speech and incoming:
                incoming = incoming[:-1]

            # 3. Deduplicate overlap across chunk boundaries + forgive immediate self-correction
            incoming = self._deduplicate_overlap_and_self_correct(incoming)
            self._prev_chunk_tail = raw_incoming_tail

            if incoming:
                self.raw_chunks.append(" ".join(w.text for w in incoming))

            # Track whether the next request needs a continuous-context recovery window.
            if is_recovery:
                if ends_mid_speech:
                    self.awaiting_recovery = True
                elif incoming:
                    self.awaiting_recovery = False
                else:
                    self.awaiting_recovery = True
            else:
                self.awaiting_recovery = bool(ends_mid_speech)

            if not incoming:
                return self.snapshot(
                    chunk_text=chunk_text,
                    chunk_word_count=0,
                    should_alert=False,
                    alert_reason=None,
                    latency_ms=latency_ms,
                )

            # 4. Mode-specific alignment: strict pointer-lock vs non-blocking global DP window
            alerts: list[dict[str, Any]] = []
            prev_pointer = self.pointer
            if self.mode == "strict":
                self._process_strict_chunk(incoming, alerts)
            else:
                self._process_flowing_dp_chunk(incoming, alerts)

            if self.pointer > prev_pointer:
                self._last_progress_wall = self.updated_at

            return self.snapshot(
                chunk_text=chunk_text,
                chunk_word_count=len(incoming),
                should_alert=bool(alerts),
                alert_reason=(alerts[-1]["reason"] if alerts else None),
                latency_ms=latency_ms,
                alerts=alerts,
            )

    def has_suspicious_errors_for_reconciliation(self) -> bool:
        """Return True if live chunking left any missing/substituted/extra words worth verifying
        against the unbroken full recording."""
        with self.lock:
            c = self._current_counts()
            return (c["missing"] + c["substituted"] + c["extra"]) > 0

    def reconcile_with_full_transcription(
        self,
        full_transcribed_words: list[TranscribedWord],
    ) -> None:
        """Re-check live-chunk errors against the full continuous recording's blind transcription.

        Any word marked missing/substituted/extra due to a 3-5s chunk cut that the unbroken full
        recording clearly matched is healed cleanly, while hinted words stay marked 'hinted'.
        """
        if not full_transcribed_words:
            return
        full_rep = compare_recitation(
            self.ayat,
            full_transcribed_words,
            mode=self.mode,
            confidence_threshold=self.confidence_threshold,
            start_word_offset=self.start_word_offset,
        )
        # Expand each WordDiff back onto its underlying ReferenceWord slot(s)
        # so 2-to-1 Uthmani split-merges (e.g. أَنْ لَا <-> أَلَّا) map cleanly onto both slots!
        expanded_expected: list[WordDiff] = []
        for fw in full_rep.words:
            if fw.expected is None:
                continue
            word_count = max(1, len(fw.expected.split()))
            for _ in range(word_count):
                expanded_expected.append(fw)
        with self.lock:
            if len(expanded_expected) != len(self.slots):
                return
            healed_any = False
            for slot, fw in zip(self.slots, expanded_expected):
                if slot.hinted or slot.skipped_by_user:
                    # Never erase an explicit user hint or an explicitly skipped mistake
                    continue
                if slot.status in ("missing", "error", "hidden") and fw.status in ("correct", "diacritic_possible"):
                    slot.actual = fw.actual
                    slot.confidence = fw.confidence
                    slot.low_confidence = False
                    slot.diacritic_diffs = fw.diacritic_diffs
                    slot.layer1_status = "correct"
                    if fw.status == "diacritic_possible":
                        slot.status = "diacritic_possible"
                        slot.color = "yellow"
                        slot.note_ar = fw.note_ar
                    else:
                        slot.status = "correct"
                        slot.color = "green"
                        if slot.self_corrected:
                            slot.note_ar = "صححتها بنفسك"
                        else:
                            slot.note_ar = None
                    healed_any = True
            # If full transcription had zero extra words, drop chunk-boundary spurious extras
            if full_rep.counts["extra"] == 0 and self.extra_words:
                self.extra_words.clear()
                healed_any = True
            if healed_any:
                self.reconciled_with_full_audio = True
                if full_rep.transcribed_text:
                    self.raw_chunks = [full_rep.transcribed_text]

    def hint_current_word(self) -> tuple[LiveChunkOutcome, Optional[dict[str, Any]]]:
        """Reveal ONLY the next expected word in gold («لمّح لي») and hand control back to the user."""
        with self.lock:
            if self.finished:
                return self.snapshot(), None
            self.updated_at = time.monotonic()
            hinted_info: Optional[dict[str, Any]] = None
            if self.pointer < len(self.slots):
                slot = self.slots[self.pointer]
                slot.hinted = True
                slot.status = "hinted"
                slot.layer1_status = "hinted"
                slot.color = "gold"
                slot.alert_played = True
                slot.note_ar = "تلميح — لم تُقرأ من الذاكرة"
                hinted_info = {
                    "index": slot.index,
                    "surah": slot.ref.surah,
                    "ayah": slot.ref.ayah,
                    "text": slot.ref.text,
                    "expected": slot.ref.text,
                }
            return self.snapshot(), hinted_info

    def skip_current_word(self) -> LiveChunkOutcome:
        """Advance past the current pointer word when the user clicks «تخطي»."""
        with self.lock:
            if self.finished:
                return self.snapshot()
            self.updated_at = time.monotonic()
            if self.pointer < len(self.slots):
                slot = self.slots[self.pointer]
                slot.skipped_by_user = True
                if slot.status == "hinted":
                    slot.note_ar = "تلميح (تم التخطي)"
                elif slot.status == "error":
                    slot.note_ar = "كلمة مُبدَلة (تم التخطي)"
                elif slot.status == "uncertain":
                    slot.note_ar = "غير متأكد (تم التخطي)"
                else:
                    slot.status = "missing"
                    slot.layer1_status = "missing"
                    slot.color = "red"
                    slot.note_ar = "كلمة ناقصة (تم التخطي)"
                slot.alert_played = True
                if self._golden_session is not None:
                    rel_pointer = self.pointer
                    mapped = self._golden_session.map_to_tanzil_slots()
                    if 0 <= rel_pointer < len(mapped):
                        ent = mapped[rel_pointer]
                        self._golden_session.skip_at(ent["ayah_idx"], ent["golden_idx"])
                self.pointer += 1
            return self.snapshot()

    def _collect_final_missing_alerts_locked(self) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        if self.finished:
            return alerts
        self._flush_pending_locked(alerts)
        for slot in self.slots:
            if (
                slot.status == "hidden"
                and not slot.skipped_by_user
                and not slot.hinted
                and not slot.alert_played
            ):
                slot.alert_played = True
                self._record_alert(
                    alerts,
                    reason="missing",
                    word_index=slot.index,
                    expected=slot.ref.text,
                )
        return alerts

    def collect_final_missing_alerts(self) -> list[dict[str, Any]]:
        """Detect unreached trailing words at session end (e.g. skipping the last word).

        Words the user explicitly skipped or hinted are excluded. Each newly detected missing
        word produces exactly one alert event so the client can beep once when finishing.
        """
        with self.lock:
            return self._collect_final_missing_alerts_locked()

    def finalize_report(self) -> ComparisonReport:
        """Build the final ComparisonReport guaranteed to match the live session results."""
        with self.lock:
            return self._finalize_report_locked()

    def _finalize_report_locked(self) -> ComparisonReport:
        if True:
            self._flush_pending_locked([])
            self.finished = True
            self.updated_at = time.monotonic()

            extras_by_pos: dict[int, list[ExtraWordRecord]] = {}
            for ex in self.extra_words:
                extras_by_pos.setdefault(ex.before_index, []).append(ex)

            word_diffs: list[WordDiff] = []
            counts = {
                "correct": 0,
                "missing": 0,
                "extra": 0,
                "substituted": 0,
                "uncertain": 0,
                "diacritic_possible": 0,
                "hinted": 0,
            }
            uncertain_mismatch = 0

            def _emit_extras(pos: int) -> None:
                nonlocal uncertain_mismatch
                for ex in extras_by_pos.get(pos, ()):
                    if ex.low_confidence:
                        counts["uncertain"] += 1
                        uncertain_mismatch += 1
                        word_diffs.append(
                            WordDiff(
                                status="uncertain",
                                layer1_status="extra",
                                color="yellow",
                                expected=None,
                                actual=ex.text,
                                surah=self.surah,
                                ayah=ex.ayah,
                                confidence=ex.confidence,
                                low_confidence=True,
                                diacritic_diffs=(),
                                note_ar="غير متأكد (كلمة زائدة محتملة) — استمع مجدداً",
                                word_index_in_ayah=None,
                            )
                        )
                    else:
                        counts["extra"] += 1
                        word_diffs.append(
                            WordDiff(
                                status="extra",
                                layer1_status="extra",
                                color="red",
                                expected=None,
                                actual=ex.text,
                                surah=self.surah,
                                ayah=ex.ayah,
                                confidence=ex.confidence,
                                low_confidence=False,
                                diacritic_diffs=(),
                                note_ar="كلمة زائدة",
                                word_index_in_ayah=None,
                            )
                        )

            for idx, slot in enumerate(self.slots):
                _emit_extras(idx)

                if slot.status == "correct":
                    counts["correct"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="correct",
                            layer1_status="correct",
                            color="green",
                            expected=slot.ref.text,
                            actual=slot.actual,
                            surah=slot.ref.surah,
                            ayah=slot.ref.ayah,
                            confidence=slot.confidence,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar=("صححتها بنفسك" if slot.self_corrected else None),
                            self_corrected=bool(slot.self_corrected),
                            word_index_in_ayah=slot.ref.word_index_in_ayah,
                        )
                    )
                elif slot.status == "hinted":
                    counts["hinted"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="hinted",
                            layer1_status="hinted",
                            color="gold",
                            expected=slot.ref.text,
                            actual=slot.actual,
                            surah=slot.ref.surah,
                            ayah=slot.ref.ayah,
                            confidence=slot.confidence,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar="تلميح — لم تُقرأ من الذاكرة (-0.35)",
                            word_index_in_ayah=slot.ref.word_index_in_ayah,
                        )
                    )
                elif slot.status == "diacritic_possible":
                    counts["correct"] += 1
                    counts["diacritic_possible"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="diacritic_possible",
                            layer1_status="correct",
                            color="yellow",
                            expected=slot.ref.text,
                            actual=slot.actual,
                            surah=slot.ref.surah,
                            ayah=slot.ref.ayah,
                            confidence=slot.confidence,
                            low_confidence=False,
                            diacritic_diffs=slot.diacritic_diffs,
                            note_ar="احتمال خطأ في التشكيل — راجع النطق",
                            word_index_in_ayah=slot.ref.word_index_in_ayah,
                        )
                    )
                elif slot.status == "uncertain":
                    counts["uncertain"] += 1
                    if slot.layer1_status != "correct":
                        uncertain_mismatch += 1
                    word_diffs.append(
                        WordDiff(
                            status="uncertain",
                            layer1_status=slot.layer1_status if slot.layer1_status != "pending" else "substituted",
                            color="yellow",
                            expected=slot.ref.text,
                            actual=slot.actual,
                            surah=slot.ref.surah,
                            ayah=slot.ref.ayah,
                            confidence=slot.confidence,
                            low_confidence=True,
                            diacritic_diffs=slot.diacritic_diffs,
                            note_ar="غير متأكد — استمع مجدداً",
                            word_index_in_ayah=slot.ref.word_index_in_ayah,
                        )
                    )
                elif slot.status == "error":
                    counts["substituted"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="substituted",
                            layer1_status="substituted",
                            color="red",
                            expected=slot.ref.text,
                            actual=slot.actual,
                            surah=slot.ref.surah,
                            ayah=slot.ref.ayah,
                            confidence=slot.confidence,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar="كلمة مُبدَلة",
                            word_index_in_ayah=slot.ref.word_index_in_ayah,
                        )
                    )
                else:
                    counts["missing"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="missing",
                            layer1_status="missing",
                            color="red",
                            expected=slot.ref.text,
                            actual=None,
                            surah=slot.ref.surah,
                            ayah=slot.ref.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar="كلمة ناقصة",
                            word_index_in_ayah=slot.ref.word_index_in_ayah,
                        )
                    )

            _emit_extras(len(self.slots))

            score = _compute_score(
                len(self.slots),
                missing=counts["missing"],
                substituted=counts["substituted"],
                extra=counts["extra"],
                uncertain_mismatch=uncertain_mismatch,
                diacritic_possible=counts["diacritic_possible"],
                mode=self.mode,
                hinted=counts["hinted"],
            )

            return ComparisonReport(
                surah=self.surah,
                start_ayah=self.start_ayah,
                end_ayah=self.end_ayah,
                mode=self.mode,
                confidence_threshold=self.confidence_threshold,
                score=score,
                total_expected_words=len(self.slots),
                counts=counts,
                words=tuple(word_diffs),
                expected_text=self.expected_text,
                transcribed_text=" ".join(self.raw_chunks).strip(),
                stripped_istiadha=self.stripped_istiadha,
                leading_basmala=self.leading_basmala,
            )


class LiveSessionManager:
    """Thread-safe in-memory registry for active live recitation sessions."""

    def __init__(self, ttl_seconds: float = 7200.0) -> None:
        self._sessions: dict[str, LiveRecitationSession] = {}
        self._lock = threading.Lock()
        self._ttl = ttl_seconds

    def _prune_locked(self) -> None:
        now = time.monotonic()
        expired = [
            sid for sid, sess in self._sessions.items()
            if (now - sess.updated_at) > self._ttl
        ]
        for sid in expired:
            sess = self._sessions.pop(sid, None)
            if sess is not None:
                sess.clear_audio_buffer()

    def create(
        self,
        *,
        ayat: list[Ayah],
        surah_name_ar: str,
        mode: str = "normal",
        confidence_threshold: float = DEFAULT_UNCERTAIN_THRESHOLD,
        alert_sensitivity: str = DEFAULT_SENSITIVITY,
        start_word_offset: int = 0,
    ) -> LiveRecitationSession:
        with self._lock:
            self._prune_locked()
            sid = uuid.uuid4().hex
            sess = LiveRecitationSession(
                session_id=sid,
                ayat=ayat,
                surah_name_ar=surah_name_ar,
                mode=mode,
                confidence_threshold=confidence_threshold,
                alert_sensitivity=alert_sensitivity,
                start_word_offset=start_word_offset,
            )
            self._sessions[sid] = sess
            return sess

    def get(self, session_id: str) -> Optional[LiveRecitationSession]:
        with self._lock:
            self._prune_locked()
            return self._sessions.get(session_id)

    def pop(self, session_id: str) -> Optional[LiveRecitationSession]:
        with self._lock:
            return self._sessions.pop(session_id, None)
