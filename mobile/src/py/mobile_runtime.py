"""In-browser Python runtime for Same3 (سمع) / Tasmee3.

Runs inside Pyodide on Android (via the Capacitor WebView). It wraps the
existing FastAPI application, bridges Golden Quran Tasmee Engine calls to the
native `TasmeeGolden` Capacitor plugin (libtasmee_golden.so + model.tsm), and
exposes an ASGI bridge to JavaScript.

Pyodide is retained intentionally so the entire existing FastAPI backend,
SQLite history/mistakes/adhkar/quran-wird database (preserving 100% upgrade
compatibility with v1.0.1 IndexedDB backups), and shared Python grading +
mitigation logic work identically on Desktop and Android.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import io
import json
import os
import pathlib
import sys
import time
import traceback
import uuid
import zipfile
from typing import Any, Optional

try:
    APPZIP  # type: ignore[name-defined]
except NameError:
    APPZIP = None
try:
    RESTORE_DB_B64  # type: ignore[name-defined]
except NameError:
    RESTORE_DB_B64 = ""

_MOBILE_REQ_META = "{}"
_MOBILE_REQ_BODY_PATH = "/tmp/tasmee3_req_body"

_MOBILE_APP = None
_MOBILE_BRIDGE = None
_MOBILE_LOCK = None


def _log(msg: str) -> None:
    try:
        print(f"[tasmee3-mobile] {msg}")
    except Exception:
        pass


def _install_ssl_stub_if_missing() -> None:
    """Install a minimal ssl stub when running in Pyodide without the unvendored ssl wheel.

    Pyodide 0.28.3 unvendored stdlib `ssl` (and we omit the ssl/libopenssl wheels to
    keep the offline APK small). `anyio` 4.9.0 eagerly imports `anyio._core._sockets`
    -> `import ssl` on `import anyio.to_thread`. On desktop/environments with real
    `ssl`, this is a no-op so real `ssl` is preserved.
    """
    try:
        import ssl  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    import types

    stub = types.ModuleType("ssl")
    stub.__doc__ = "Minimal ssl stub for Pyodide (unvendored ssl)."

    class _SSLError(OSError):
        pass

    class _SSLStubObject:
        pass

    class _Purpose:
        SERVER_AUTH = "SERVER_AUTH"
        CLIENT_AUTH = "CLIENT_AUTH"

    stub.SSLError = _SSLError  # type: ignore[attr-defined]
    stub.SSLEOFError = _SSLError  # type: ignore[attr-defined]
    stub.SSLWantReadError = _SSLError  # type: ignore[attr-defined]
    stub.SSLWantWriteError = _SSLError  # type: ignore[attr-defined]
    stub.SSLSyscallError = _SSLError  # type: ignore[attr-defined]
    stub.SSLContext = _SSLStubObject  # type: ignore[attr-defined]
    stub.SSLObject = _SSLStubObject  # type: ignore[attr-defined]
    stub.MemoryBIO = _SSLStubObject  # type: ignore[attr-defined]
    stub.Purpose = _Purpose  # type: ignore[attr-defined]
    stub.create_default_context = lambda *a, **kw: _SSLStubObject()  # type: ignore[attr-defined]
    sys.modules["ssl"] = stub


def _install_stubs() -> None:
    """Patch anyio.to_thread.run_sync to run inline/awaitable inside Pyodide."""
    _install_ssl_stub_if_missing()

    if "tasmee3.api.app" in sys.modules:
        return

    import anyio.to_thread

    async def _inline_run_sync(func, *args, abandon_on_cancel=False, limiter=None, **kwargs):
        result = func(*args, **kwargs)
        if inspect.isawaitable(result):
            result = await result
        return result

    anyio.to_thread.run_sync = _inline_run_sync


def _setup_environment() -> None:
    os.makedirs("/app", exist_ok=True)
    os.makedirs("/data", exist_ok=True)
    os.makedirs("/models", exist_ok=True)
    os.makedirs("/tmp", exist_ok=True)

    raw = b""
    if APPZIP is not None:
        try:
            raw = bytes(APPZIP)
        except Exception:
            raw = b""
    if not raw:
        for zip_path in ("/app.zip", "/pyodide/app.zip"):
            if not os.path.exists(zip_path):
                continue
            try:
                raw = pathlib.Path(zip_path).read_bytes()
                break
            except Exception as exc:  # noqa: BLE001
                _log(f"could not read {zip_path}: {exc}")

    if raw:
        if not os.path.exists("/app/tasmee3/api/app.py"):
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                zf.extractall("/app")
    if "/app" not in sys.path:
        sys.path.insert(0, "/app")
    vendor = "/app/tasmee3/vendor"
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    os.environ["TASMEE3_DATA_DIR"] = "/data"
    os.environ["TASMEE3_MODEL_DIR"] = "/models"

    db_b64 = str(RESTORE_DB_B64 or "")
    if db_b64:
        try:
            db_bytes = base64.b64decode(db_b64)
            if db_bytes:
                pathlib.Path("/data/history.db").write_bytes(db_bytes)
        except Exception as exc:  # noqa: BLE001
            _log(f"could not restore database: {exc}")


class _JsGoldenBridge:
    """Thin awaitable wrapper around window.tasmee3Native Golden plugin methods."""

    @staticmethod
    def _bridge():
        import js

        scope = getattr(js, "window", None) or js
        bridge = getattr(scope, "tasmee3Native", None)
        if bridge is None:
            raise RuntimeError("Native Golden speech recognition bridge is not available.")
        return bridge

    async def check_passage(
        self, pcm_b64: str, surah: int, start_ayah: int, end_ayah: int, start_word_offset: int = 0
    ) -> dict[str, Any]:
        raw = await self._bridge().checkPassage(
            pcm_b64, int(surah), int(start_ayah), int(end_ayah), int(start_word_offset)
        )
        return json.loads(str(raw or "{}"))

    async def live_start(
        self, session_id: str, surah: int, start_ayah: int, end_ayah: int, start_word_offset: int = 0
    ) -> dict[str, Any]:
        raw = await self._bridge().liveStart(
            session_id, int(surah), int(start_ayah), int(end_ayah), int(start_word_offset)
        )
        return json.loads(str(raw or "{}"))

    async def live_feed(self, session_id: str, pcm_b64: str) -> dict[str, Any]:
        raw = await self._bridge().liveFeed(session_id, pcm_b64)
        return json.loads(str(raw or "{}"))

    async def live_skip(self, session_id: str, ayah_idx: int, word_idx: int) -> dict[str, Any]:
        raw = await self._bridge().liveSkip(session_id, int(ayah_idx), int(word_idx))
        return json.loads(str(raw or "{}"))

    async def live_resync(
        self, session_id: str, from_ayah: int, to_ayah: int, phonemes: str
    ) -> dict[str, Any]:
        raw = await self._bridge().liveResync(session_id, int(from_ayah), int(to_ayah), str(phonemes or ""))
        return json.loads(str(raw or "{}"))

    async def live_end(self, session_id: str) -> dict[str, Any]:
        raw = await self._bridge().liveEnd(session_id)
        return json.loads(str(raw or "{}"))

    async def live_cancel(self, session_id: str) -> None:
        try:
            await self._bridge().liveCancel(session_id)
        except Exception:
            pass

    async def matcher_grade(self, surah: int, ayah: int, phonemes: str) -> Optional[dict[str, Any]]:
        try:
            raw = await self._bridge().matcherGrade(int(surah), int(ayah), str(phonemes or ""))
            if not raw or str(raw) == "null":
                return None
            return json.loads(str(raw))
        except Exception:
            return None

    async def locate(self, phonemes: str) -> Optional[dict[str, Any]]:
        try:
            raw = await self._bridge().locate(str(phonemes or ""))
            if not raw or str(raw) == "null":
                return None
            return json.loads(str(raw))
        except Exception:
            return None


def _samples_to_pcm16_b64(audio) -> str:
    import numpy as np

    if audio is None or len(audio) == 0:
        return ""
    arr = np.ascontiguousarray(audio.reshape(-1), dtype=np.float32)
    pcm = np.clip(np.round(arr * 32768.0), -32768, 32767).astype("<i2")
    return base64.b64encode(pcm.tobytes()).decode("ascii")


def _find_near_twin_swaps_from_skels(exp_skel: str, heard_skel: str, *, is_ta_end: bool = False):
    from tasmee3.golden_engine import _NEAR_TWIN_SET, _align_skeletons

    if not exp_skel or not heard_skel or exp_skel == heard_skel:
        return []
    swaps = []
    for pos, e_ch, h_ch in _align_skeletons(exp_skel, heard_skel):
        if (e_ch, h_ch) not in _NEAR_TWIN_SET:
            continue
        if pos == len(exp_skel) - 1 and {e_ch, h_ch} == {"ه", "ت"}:
            continue
        if is_ta_end and pos == len(exp_skel) - 1 and h_ch in ("ه", "ت"):
            continue
        swaps.append((pos, e_ch, h_ch))
    return swaps


class _MobileGoldenSession:
    """Mobile adapter mirroring GoldenMitigatedSession over the native TasmeeGolden plugin."""

    is_async = True

    def __init__(
        self,
        *,
        bridge: _JsGoldenBridge,
        lock: asyncio.Lock,
        ayat: list,
        mode: str = "normal",
        start_word_offset: int = 0,
        stall_timeout_s: float = 4.5,
        alert_sensitivity: str = "normal",
    ) -> None:
        from tasmee3.engine.normalize import tokenize_reference_ayat

        self._bridge = bridge
        self._lock = lock
        self._sid = uuid.uuid4().hex
        self._started = False
        self._closed = False
        self.ayat = list(ayat)
        self.surah = ayat[0].surah
        self.start_ayah = ayat[0].ayah
        self.end_ayah = ayat[-1].ayah
        self.mode = mode
        self.alert_sensitivity = str(alert_sensitivity or "normal").strip().lower()
        self.start_word_offset = max(0, int(start_word_offset))
        self.stall_timeout_s = max(1.0, float(stall_timeout_s))

        all_refs = tokenize_reference_ayat(ayat)
        self.ref_words = (
            all_refs[self.start_word_offset :]
            if 0 < self.start_word_offset < len(all_refs)
            else all_refs
        )
        self.expected_text = " ".join(w.text for w in self.ref_words)

        self._ayah_tanzil_offsets: list[tuple[int, int]] = []
        cursor_t = 0
        for ay in self.ayat:
            cnt = len(tokenize_reference_ayat([ay]))
            self._ayah_tanzil_offsets.append((cursor_t, cnt))
            cursor_t += cnt

        self._native_ayahs: list[dict[str, Any]] = [
            {
                "number": ay.ayah,
                "complete": False,
                "words": [
                    {"index": i, "status": "pending", "reason": None, "heard": "", "excluded": False}
                    for i in range(len(tokenize_reference_ayat([ay])))
                ],
            }
            for ay in self.ayat
        ]
        self.done = False
        self.all_finals: list[str] = []
        self.all_readable_finals: list[str] = []
        self._pending_partial = ""
        self.extras: list[Any] = []
        self._extra_keys: set[str] = set()
        self._near_twin_map: dict[tuple[int, int], list[tuple[int, str, str]]] = {}
        self._forced_status: dict[tuple[int, int], tuple[str, str]] = {}
        self._ever_errored: set[tuple[int, int]] = set()
        self._self_corrected: set[tuple[int, int]] = set()
        self._locator_result: Optional[dict[str, Any]] = None
        self._total_audio_s = 0.0
        self._last_progress_audio_s = 0.0
        self._last_progress_wall = time.monotonic()
        self._speech_seen = False

    def _golden_to_tanzil_slot(self, a_idx: int, g_idx: int) -> int:
        if not (0 <= a_idx < len(self._ayah_tanzil_offsets)):
            return len(self.ref_words)
        start, t_cnt = self._ayah_tanzil_offsets[a_idx]
        g_cnt = len(self._native_ayahs[a_idx]["words"]) if a_idx < len(self._native_ayahs) else t_cnt
        if g_cnt <= 0 or t_cnt <= 0:
            return max(0, start - self.start_word_offset)
        rel = g_idx if g_cnt == t_cnt else min(t_cnt - 1, int(g_idx * t_cnt / g_cnt))
        return max(0, start + rel - self.start_word_offset)

    def _ayah_end_tanzil_slot(self, a_idx: int) -> int:
        if 0 <= a_idx < len(self._ayah_tanzil_offsets):
            start, cnt = self._ayah_tanzil_offsets[a_idx]
            return max(0, start + cnt - self.start_word_offset)
        return len(self.ref_words)

    def _count_judged(self) -> int:
        cnt = 0
        for ay in self._native_ayahs:
            for w in ay.get("words", ()):
                if w.get("status") in ("correct", "harakat", "wrong"):
                    cnt += 1
        return cnt

    def _current_ayah_index(self) -> int:
        for i, ay in enumerate(self._native_ayahs):
            if not ay.get("complete"):
                return i
        return max(0, len(self._native_ayahs) - 1)

    def _apply_native_payload(self, data: dict[str, Any]) -> None:
        if not data:
            return
        if isinstance(data.get("ayahs"), list) and data["ayahs"]:
            self._native_ayahs = data["ayahs"]
            for a_idx, ay in enumerate(self._native_ayahs):
                for w_idx, w in enumerate(ay.get("words", ())):
                    key = (a_idx, w_idx)
                    st = w.get("status")
                    if st == "wrong":
                        self._ever_errored.add(key)
                    elif st in ("correct", "harakat") and key in self._ever_errored:
                        self._self_corrected.add(key)
        if "done" in data:
            self.done = bool(data["done"])
        if data.get("pending_partial"):
            self._pending_partial = str(data["pending_partial"])
            self._speech_seen = True
        for f in data.get("new_finals") or ():
            if f:
                self.all_finals.append(str(f))
                self._speech_seen = True
        for rf in data.get("new_readable_finals") or ():
            if rf:
                self.all_readable_finals.append(str(rf))
        if isinstance(data.get("finals"), list) and data["finals"]:
            self.all_finals = [str(x) for x in data["finals"] if x]
        if isinstance(data.get("readable_finals"), list) and data["readable_finals"]:
            self.all_readable_finals = [str(x) for x in data["readable_finals"] if x]
        if data.get("locator"):
            self._locator_result = data["locator"]

    async def _run_final_mitigations(
        self, new_finals: list[str], cur_before: int, before_judged: int, after_judged: int
    ) -> None:
        from tasmee3.engine.normalize import tokenize_reference_ayat
        from tasmee3.golden_engine import GoldenExtraRecord, _skeleton_similarity

        for final_clean in new_finals:
            if not final_clean:
                continue
            # Strict near-twin + mid-ayah extra check on completed/touched ayat
            cur_after = self._current_ayah_index()
            for a_idx in range(cur_before, min(len(self.ayat), cur_after + 1)):
                ay_num = self.ayat[a_idx].ayah
                mg = await self._bridge.matcher_grade(self.surah, ay_num, final_clean)
                if not mg:
                    continue
                words_mg = mg.get("words") or []
                is_ta_last = self.ayat[a_idx].text.strip().endswith(("ة", "ةً", "ةٌ", "ةٍ", "ةَ", "ةُ", "ةِ"))
                n_w = len(words_mg)
                for mw in words_mg:
                    w_i = int(mw.get("word_index", 0))
                    grade = int(mw.get("grade", 5))
                    e_sk = str(mw.get("exp_skel") or "")
                    h_sk = str(mw.get("heard_skel") or "")
                    if grade == 0 and e_sk and h_sk:
                        swaps = _find_near_twin_swaps_from_skels(
                            e_sk, h_sk, is_ta_end=(is_ta_last and w_i == n_w - 1)
                        )
                        if swaps:
                            self._near_twin_map[(a_idx, w_i)] = swaps

            # Repeated completed ayah check when final made zero forward progress
            if after_judged == before_judged and cur_before > 0:
                best_rep = None
                for prev_idx in range(cur_before):
                    if not self._native_ayahs[prev_idx].get("complete"):
                        continue
                    if len(self._native_ayahs[prev_idx].get("words") or ()) < 2:
                        continue
                    ay_num = self.ayat[prev_idx].ayah
                    mg = await self._bridge.matcher_grade(self.surah, ay_num, final_clean)
                    if not mg:
                        continue
                    matched = int(mg.get("matched", 0))
                    exp_len = max(1, int(mg.get("full_exp_skel_len", 1)))
                    h_len = max(1, int(mg.get("full_heard_skel_len", 1)))
                    ratio = matched / float(exp_len)
                    len_ratio = min(h_len, exp_len) / float(max(h_len, exp_len))
                    if ratio >= 0.68 and matched >= 4 and len_ratio >= 0.60:
                        score_c = 0.65 * ratio + 0.35 * len_ratio
                        if best_rep is None or (score_c, prev_idx) > (best_rep[0], best_rep[1]):
                            best_rep = (score_c, prev_idx, ay_num)
                if best_rep is not None:
                    _, prev_idx, ay_num = best_rep
                    t_words = tokenize_reference_ayat([self.ayat[prev_idx]])
                    pos = self._ayah_end_tanzil_slot(prev_idx)
                    for wi, tw in enumerate(t_words):
                        k = f"rep-ayah:{prev_idx}:{len(self.all_finals)}:{wi}"
                        if k not in self._extra_keys:
                            self._extra_keys.add(k)
                            self.extras.append(GoldenExtraRecord(pos, tw.text, ay_num, k))
                    continue

            # Lookahead resync if current ayah stalled
            if (
                not self.done
                and cur_before + 1 < len(self.ayat)
                and not self._native_ayahs[cur_before].get("complete")
            ):
                cur_mg = await self._bridge.matcher_grade(self.surah, self.ayat[cur_before].ayah, final_clean)
                cur_ratio = (
                    int(cur_mg.get("matched", 0)) / float(max(1, int(cur_mg.get("full_exp_skel_len", 1))))
                    if cur_mg
                    else 0.0
                )
                best_t = None
                for t_idx in range(cur_before + 1, min(len(self.ayat), cur_before + 4)):
                    t_mg = await self._bridge.matcher_grade(self.surah, self.ayat[t_idx].ayah, final_clean)
                    if not t_mg:
                        continue
                    t_matched = int(t_mg.get("matched", 0))
                    t_full = max(1, int(t_mg.get("full_exp_skel_len", 1)))
                    t_ratio = t_matched / float(t_full)
                    if t_ratio >= 0.72 and t_matched >= 4 and (
                        t_ratio >= cur_ratio + 0.15 or (after_judged == before_judged and cur_ratio < 0.65)
                    ):
                        if best_t is None or t_ratio > best_t[1]:
                            best_t = (t_idx, t_ratio, t_mg)
                if best_t is not None and self._started:
                    t_idx, _, _ = best_t
                    for skip_a in range(cur_before, t_idx):
                        for w_i, wd in enumerate(self._native_ayahs[skip_a].get("words") or ()):
                            if wd.get("status") in ("pending", "current", "wrong"):
                                self._forced_status[(skip_a, w_i)] = ("missing", "")
                    resync_data = await self._bridge.live_resync(self._sid, cur_before, t_idx, final_clean)
                    self._apply_native_payload(resync_data)

    async def feed_audio_async(self, samples) -> None:
        if self.done or self._closed:
            return
        async with self._lock:
            if not self._started:
                init_data = await self._bridge.live_start(
                    self._sid, self.surah, self.start_ayah, self.end_ayah, self.start_word_offset
                )
                self._started = True
                self._apply_native_payload(init_data)
            if samples is None or len(samples) == 0:
                return
            self._total_audio_s += len(samples) / 16000.0
            cur_before = self._current_ayah_index()
            before_judged = self._count_judged()
            pcm_b64 = _samples_to_pcm16_b64(samples)
            data = await self._bridge.live_feed(self._sid, pcm_b64)
            self._apply_native_payload(data)
            after_judged = self._count_judged()
            if after_judged > before_judged:
                self._last_progress_audio_s = self._total_audio_s
                self._last_progress_wall = time.monotonic()
            new_finals = [str(f) for f in (data.get("new_finals") or ()) if f]
            if new_finals:
                await self._run_final_mitigations(new_finals, cur_before, before_judged, after_judged)

    async def end_audio_async(self) -> None:
        if self._closed:
            return
        async with self._lock:
            if self._started:
                cur_before = self._current_ayah_index()
                before_judged = self._count_judged()
                data = await self._bridge.live_end(self._sid)
                self._started = False
                self._apply_native_payload(data)
                after_judged = self._count_judged()
                new_finals = [str(f) for f in (data.get("new_finals") or ()) if f]
                if new_finals:
                    await self._run_final_mitigations(new_finals, cur_before, before_judged, after_judged)
        self._finalize_incomplete_words()

    def check_stall_watchdog(self, now: Optional[float] = None):
        if self.done or not self._speech_seen:
            return None
        ts = time.monotonic() if now is None else now
        if (self._total_audio_s - self._last_progress_audio_s) < self.stall_timeout_s and (
            ts - self._last_progress_wall
        ) < self.stall_timeout_s:
            return None
        cur_a = self._current_ayah_index()
        words = self._native_ayahs[cur_a].get("words") or []
        for w_idx, wd in enumerate(words):
            if wd.get("status") in ("pending", "current"):
                wd["status"] = "wrong"
                self._forced_status[(cur_a, w_idx)] = ("missing", "")
                self._last_progress_audio_s = self._total_audio_s
                self._last_progress_wall = ts
                return (cur_a, w_idx, "missing")
        return None

    def skip_at(self, a_idx: int, w_idx: int) -> None:
        if 0 <= a_idx < len(self._native_ayahs):
            words = self._native_ayahs[a_idx].get("words") or []
            if 0 <= w_idx < len(words):
                words[w_idx]["status"] = "wrong"
                self._forced_status[(a_idx, w_idx)] = ("missing", "")

    def close(self) -> None:
        self._closed = True
        if self._started:
            sid = self._sid
            self._started = False
            try:
                asyncio.ensure_future(self._bridge.live_cancel(sid))
            except Exception:
                pass

    def _finalize_incomplete_words(self) -> None:
        for a_idx, ay in enumerate(self._native_ayahs):
            for w_idx, wd in enumerate(ay.get("words") or ()):
                if wd.get("excluded"):
                    continue
                if wd.get("status") in ("pending", "current") and (a_idx, w_idx) not in self._forced_status:
                    heard = str(wd.get("heard") or "")
                    self._forced_status[(a_idx, w_idx)] = ("substituted" if heard else "missing", heard)

    def map_to_tanzil_slots(self) -> list[dict[str, Any]]:
        from tasmee3.engine.normalize import tokenize_reference_ayat

        mapped: list[dict[str, Any]] = []
        global_t = 0
        for a_idx, ay in enumerate(self.ayat):
            t_refs = tokenize_reference_ayat([ay])
            g_words = self._native_ayahs[a_idx].get("words", []) if a_idx < len(self._native_ayahs) else []
            t_cnt = len(t_refs)
            g_cnt = len(g_words)
            for t_i, rw in enumerate(t_refs):
                if global_t < self.start_word_offset:
                    global_t += 1
                    continue
                slot_idx = global_t - self.start_word_offset
                global_t += 1
                g_idx = t_i if g_cnt == t_cnt else min(max(0, g_cnt - 1), int(t_i * g_cnt / max(1, t_cnt)))
                gw = g_words[g_idx] if g_cnt > 0 else {}
                forced = self._forced_status.get((a_idx, g_idx))
                mapped.append(
                    {
                        "slot_index": slot_idx,
                        "ayah_idx": a_idx,
                        "golden_idx": g_idx,
                        "ref": rw,
                        "golden_status": str(gw.get("status") or "pending"),
                        "reason": gw.get("reason"),
                        "heard": forced[1] if forced else str(gw.get("heard") or ""),
                        "forced_kind": forced[0] if forced else None,
                        "near_twin_swaps": self._near_twin_map.get((a_idx, g_idx), []),
                        "self_corrected": (a_idx, g_idx) in self._self_corrected,
                    }
                )
        return mapped

    def calm_isolated_substitutions(self, mapped: list[dict[str, Any]]) -> set[int]:
        if self.alert_sensitivity != "calm":
            return set()
        red_indices: set[int] = set()
        for entry in mapped:
            if entry["forced_kind"] in ("missing", "substituted") or entry["golden_status"] == "wrong":
                red_indices.add(int(entry["slot_index"]))
        isolated: set[int] = set()
        for entry in mapped:
            if entry["golden_status"] != "wrong" or entry["forced_kind"] is not None:
                continue
            if not entry.get("heard"):
                continue
            idx = int(entry["slot_index"])
            if (idx - 1) in red_indices or (idx + 1) in red_indices:
                continue
            isolated.add(idx)
        return isolated

    def build_report(
        self,
        *,
        similar_index=None,
        similar_index_getter=None,
        hinted_slots: Optional[set[int]] = None,
    ):
        from tasmee3.config import DEFAULT_UNCERTAIN_THRESHOLD
        from tasmee3.engine.compare import ComparisonReport, WordDiff, _compute_score
        from tasmee3.golden_engine import _harakat_note_and_diffs, _near_twin_note_and_diffs

        self._finalize_incomplete_words()
        hinted_set = hinted_slots or set()
        mapped = self.map_to_tanzil_slots()

        extras_by_pos: dict[int, list[Any]] = {}
        for ex in self.extras:
            extras_by_pos.setdefault(ex.before_slot_index, []).append(ex)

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
        calm_isolated = self.calm_isolated_substitutions(mapped)

        def _emit_extras(pos: int) -> None:
            for ex in extras_by_pos.get(pos, ()):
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
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة زائدة",
                        word_index_in_ayah=None,
                    )
                )

        for entry in mapped:
            idx = entry["slot_index"]
            _emit_extras(idx)
            rw = entry["ref"]
            g_status = entry["golden_status"]
            reason = entry["reason"]
            heard = entry["heard"]
            forced_kind = entry["forced_kind"]
            swaps = entry["near_twin_swaps"]
            self_corr = entry["self_corrected"]

            if idx in hinted_set:
                counts["hinted"] += 1
                word_diffs.append(
                    WordDiff(
                        status="hinted",
                        layer1_status="hinted",
                        color="gold",
                        expected=rw.text,
                        actual=heard or None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="تلميح — لم تُقرأ من الذاكرة (-0.35)",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )
            elif forced_kind == "missing":
                counts["missing"] += 1
                word_diffs.append(
                    WordDiff(
                        status="missing",
                        layer1_status="missing",
                        color="red",
                        expected=rw.text,
                        actual=None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة ناقصة",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )
            elif forced_kind == "substituted":
                counts["substituted"] += 1
                word_diffs.append(
                    WordDiff(
                        status="substituted",
                        layer1_status="substituted",
                        color="red",
                        expected=rw.text,
                        actual=heard or None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة مُبدَلة",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )
            elif g_status == "correct":
                if self.mode == "strict" and swaps:
                    counts["correct"] += 1
                    counts["diacritic_possible"] += 1
                    note_ar, diffs = _near_twin_note_and_diffs(swaps)
                    word_diffs.append(
                        WordDiff(
                            status="diacritic_possible",
                            layer1_status="correct",
                            color="yellow",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=diffs,
                            note_ar=note_ar,
                            word_index_in_ayah=rw.word_index_in_ayah,
                            harakat_reason="near_twin",
                        )
                    )
                else:
                    counts["correct"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="correct",
                            layer1_status="correct",
                            color="green",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar=("صححتها بنفسك" if self_corr else None),
                            word_index_in_ayah=rw.word_index_in_ayah,
                            self_corrected=self_corr,
                        )
                    )
            elif g_status == "harakat":
                if self.mode == "light":
                    counts["correct"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="correct",
                            layer1_status="correct",
                            color="green",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar=None,
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
                else:
                    counts["correct"] += 1
                    counts["diacritic_possible"] += 1
                    note_ar, diffs = _harakat_note_and_diffs(reason, rw.text)
                    word_diffs.append(
                        WordDiff(
                            status="diacritic_possible",
                            layer1_status="correct",
                            color="yellow",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=diffs,
                            note_ar=note_ar,
                            word_index_in_ayah=rw.word_index_in_ayah,
                            harakat_reason=reason or "vowel",
                        )
                    )
            elif g_status == "wrong":
                if idx in calm_isolated:
                    counts["uncertain"] += 1
                    uncertain_mismatch += 1
                    word_diffs.append(
                        WordDiff(
                            status="uncertain",
                            layer1_status="substituted",
                            color="yellow",
                            expected=rw.text,
                            actual=heard,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=True,
                            diacritic_diffs=(),
                            note_ar="غير متأكد — استمع مجدداً وتأكد من النطق",
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
                elif heard:
                    counts["substituted"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="substituted",
                            layer1_status="substituted",
                            color="red",
                            expected=rw.text,
                            actual=heard,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar="كلمة مُبدَلة",
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
                else:
                    counts["missing"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="missing",
                            layer1_status="missing",
                            color="red",
                            expected=rw.text,
                            actual=None,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar="كلمة ناقصة",
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
            else:
                counts["missing"] += 1
                word_diffs.append(
                    WordDiff(
                        status="missing",
                        layer1_status="missing",
                        color="red",
                        expected=rw.text,
                        actual=None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة ناقصة",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )

        _emit_extras(len(self.ref_words))

        score = _compute_score(
            len(self.ref_words),
            missing=counts["missing"],
            substituted=counts["substituted"],
            extra=counts["extra"],
            uncertain_mismatch=uncertain_mismatch,
            diacritic_possible=counts["diacritic_possible"],
            mode=self.mode,
            hinted=counts["hinted"],
        )

        err_cnt = counts["missing"] + counts["substituted"] + counts["extra"]
        slip_payload = None
        if err_cnt >= 2 and score < 88.0 and self._locator_result and self._locator_result.get("found"):
            eff_index = similar_index or (similar_index_getter() if similar_index_getter else None)
            if eff_index is not None:
                slip_payload = eff_index.build_slip_for_candidate(
                    expected_ayat=self.ayat,
                    candidate_surah=int(self._locator_result["surah"]),
                    candidate_start_ayah=int(self._locator_result["ayah"]),
                    confidence=0.9,
                    matched_words=4,
                )

        leading_basmala = (
            "required"
            if (self.surah == 1 and self.start_ayah == 1)
            else (
                "omitted"
                if (self.start_ayah == 1 and self.surah != 9 and self.ayat[0].bismillah)
                else "not_applicable"
            )
        )

        return ComparisonReport(
            surah=self.surah,
            start_ayah=self.start_ayah,
            end_ayah=self.end_ayah,
            mode=self.mode,
            confidence_threshold=DEFAULT_UNCERTAIN_THRESHOLD,
            score=score,
            total_expected_words=len(self.ref_words),
            counts=counts,
            words=tuple(word_diffs),
            expected_text=self.expected_text,
            transcribed_text=" ".join(self.all_readable_finals).strip(),
            stripped_istiadha=False,
            leading_basmala=leading_basmala,
            similar_verse_slip=slip_payload,
        )


class _GoldenBridgeTranscriber:
    """Async transcriber delegating Golden Quran Tasmee Engine inference to the native Android plugin."""

    def __init__(self, lock: asyncio.Lock):
        self._lock = lock

    async def check_passage(
        self,
        audio,
        ayat: list,
        *,
        mode: str = "normal",
        confidence_threshold: float = 0.55,
        start_word_offset: int = 0,
        similar_index=None,
        similar_index_getter=None,
        alert_sensitivity: str = "normal",
    ):
        from tasmee3.asr import TranscribedWord, TranscriptionResult
        from tasmee3.config import AUDIO_SAMPLE_RATE

        duration_sec = float(len(audio)) / float(AUDIO_SAMPLE_RATE) if audio is not None else 0.0
        msess = _MobileGoldenSession(
            bridge=_MOBILE_BRIDGE,
            lock=self._lock,
            ayat=ayat,
            mode=mode,
            start_word_offset=start_word_offset,
            alert_sensitivity=alert_sensitivity,
        )
        async with self._lock:
            pcm_b64 = _samples_to_pcm16_b64(audio)
            data = await _MOBILE_BRIDGE.check_passage(
                pcm_b64, msess.surah, msess.start_ayah, msess.end_ayah, msess.start_word_offset
            )
            msess._apply_native_payload(data)
            if msess.all_finals:
                await msess._run_final_mitigations(msess.all_finals, 0, 0, msess._count_judged())

        report = msess.build_report(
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
            duration_seconds=round(duration_sec, 2),
            chunk_count=max(1, len(msess.all_finals)),
        )
        return report, tr

    def create_golden_session(
        self,
        ayat: list,
        *,
        mode: str = "normal",
        start_word_offset: int = 0,
        alert_sensitivity: str = "normal",
    ) -> _MobileGoldenSession:
        return _MobileGoldenSession(
            bridge=_MOBILE_BRIDGE,
            lock=self._lock,
            ayat=ayat,
            mode=mode,
            start_word_offset=start_word_offset,
            alert_sensitivity=alert_sensitivity,
        )


def _make_model_manager():
    from tasmee3.config import MODEL_FILENAME, MODEL_NAME, MODEL_SIZE_BYTES

    class MobileModelManager:
        """Golden model.tsm is bundled unmodified inside the native APK, so it is always ready."""

        def __init__(self):
            self._model_path = pathlib.Path("/models") / MODEL_FILENAME

        @property
        def model_path(self):
            return self._model_path

        def get_status(self):
            return {
                "status": "ready",
                "model_name": MODEL_NAME,
                "filename": MODEL_FILENAME,
                "model_path": str(self._model_path),
                "downloaded_bytes": MODEL_SIZE_BYTES,
                "total_bytes": MODEL_SIZE_BYTES,
                "percent": 100.0,
                "sha256_verified": True,
                "error": None,
            }

        def is_ready(self, verify_checksum: bool = False):
            return True

        def start_background_download(self):
            return self.get_status()

    return MobileModelManager()


async def _invoke_asgi(
    method: str,
    path: str,
    query_string: str,
    headers_in,
    body_bytes: bytes,
) -> dict:
    method = (method or "GET").upper()
    path = path or "/"
    query_bytes = str(query_string or "").encode("utf-8")

    header_list: list[tuple[bytes, bytes]] = []
    has_host = False
    has_content_length = False
    for pair in headers_in or []:
        try:
            name = str(pair[0]).lower()
            value = str(pair[1])
        except Exception:
            continue
        if name in ("accept-encoding", "connection", "transfer-encoding"):
            continue
        if name == "host":
            has_host = True
        if name == "content-length":
            has_content_length = True
        header_list.append(
            (name.encode("latin-1", "ignore"), value.encode("latin-1", "ignore"))
        )
    if not has_host:
        header_list.append((b"host", b"localhost"))
    if not has_content_length and (body_bytes or method in ("POST", "PUT", "PATCH")):
        header_list.append((b"content-length", str(len(body_bytes)).encode("ascii")))

    raw_path = path.encode("utf-8")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": raw_path,
        "query_string": query_bytes,
        "headers": header_list,
        "client": ("127.0.0.1", 0),
        "server": ("localhost", 443),
        "root_path": "",
        "state": {},
    }

    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    out = {"status": 500, "headers": [], "body": bytearray()}

    async def send(message):
        mtype = message.get("type")
        if mtype == "http.response.start":
            out["status"] = int(message.get("status", 200))
            out["headers"] = [
                [
                    bytes(k).decode("latin-1", "ignore"),
                    bytes(v).decode("latin-1", "ignore"),
                ]
                for k, v in message.get("headers", [])
            ]
        elif mtype == "http.response.body":
            body = message.get("body", b"")
            if body:
                out["body"].extend(body)

    await _MOBILE_APP(scope, receive, send)
    return {
        "status": out["status"],
        "headers": out["headers"],
        "body": base64.b64encode(bytes(out["body"])).decode("ascii"),
    }


def init_mobile_sync() -> None:
    """Set up modules, environment, stubs, and the FastAPI app (sync part)."""
    global _MOBILE_APP, _MOBILE_BRIDGE, _MOBILE_LOCK
    if _MOBILE_APP is not None:
        return
    _install_stubs()
    _setup_environment()

    import anyio.to_thread  # noqa: F401
    from tasmee3.api.app import create_app
    from tasmee3.storage import LocalStorage

    _MOBILE_LOCK = asyncio.Lock()
    _MOBILE_BRIDGE = _JsGoldenBridge()
    transcriber = _GoldenBridgeTranscriber(_MOBILE_LOCK)
    storage = LocalStorage(pathlib.Path("/data/history.db"))
    _MOBILE_APP = create_app(
        transcriber=transcriber,
        model_manager=_make_model_manager(),
        storage=storage,
    )
    _log("FastAPI app ready (Golden Quran Tasmee Engine)")


async def mobile_init() -> str:
    init_mobile_sync()
    return "ok"


async def mobile_handle_request() -> str:
    if _MOBILE_APP is None:
        raise RuntimeError("mobile runtime is not initialized")

    try:
        meta = json.loads(_MOBILE_REQ_META or "{}")
    except Exception:
        meta = {}

    method = str(meta.get("method") or "GET").upper()
    path = str(meta.get("path") or "/")
    query_string = str(meta.get("query") or "")
    headers_in = meta.get("headers") or []

    body_bytes = b""
    try:
        body_path_value = str(meta.get("body_path") or _MOBILE_REQ_BODY_PATH)
        if body_path_value:
            body_path = pathlib.Path(body_path_value)
            if body_path.exists():
                body_bytes = body_path.read_bytes()
    except Exception:
        body_bytes = b""

    try:
        envelope = await _invoke_asgi(method, path, query_string, headers_in, body_bytes)
    except Exception as exc:  # noqa: BLE001
        try:
            import js

            js.console.error(
                "[tasmee3-mobile] API error:",
                str(exc),
                traceback.format_exc(),
            )
        except Exception:
            pass
        payload = json.dumps(
            {"detail": "حدث خطأ داخلي أثناء معالجة الطلب. حاول مجدداً."},
            ensure_ascii=False,
        ).encode("utf-8")
        envelope = {
            "status": 500,
            "headers": [["content-type", "application/json; charset=utf-8"]],
            "body": base64.b64encode(payload).decode("ascii"),
        }
    return json.dumps(envelope)


async def mobile_call_api(
    method: str,
    path: str,
    query_string: str,
    headers_json: str,
    body_b64: str,
) -> str:
    if _MOBILE_APP is None:
        raise RuntimeError("mobile runtime is not initialized")
    try:
        headers_in = json.loads(headers_json or "[]")
    except Exception:
        headers_in = []
    body_bytes = b""
    if body_b64:
        try:
            body_bytes = base64.b64decode(body_b64)
        except Exception:
            body_bytes = b""
    envelope = await _invoke_asgi(method, path, query_string, headers_in, body_bytes)
    return json.dumps(envelope)


def mobile_export_db_b64() -> str:
    try:
        path = pathlib.Path("/data/history.db")
        if not path.exists():
            return ""
        return base64.b64encode(path.read_bytes()).decode("ascii")
    except Exception as exc:  # noqa: BLE001
        _log(f"export db failed: {exc}")
        return ""


def mobile_restore_db_b64(b64: str) -> None:
    try:
        if not b64:
            return
        data = base64.b64decode(b64)
        if data:
            pathlib.Path("/data").mkdir(parents=True, exist_ok=True)
            pathlib.Path("/data/history.db").write_bytes(data)
    except Exception as exc:  # noqa: BLE001
        _log(f"restore db failed: {exc}")
