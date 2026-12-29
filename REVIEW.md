# Self Code Review — Tasmee3 (سمّع)

A full end-to-end review of every source file, engine module, API route, storage layer, frontend script/stylesheet/HTML, build script, and test suite in `/home/mohamed/tasmee3-quran`.

---

## 1. Files Audited End-to-End

- **Core & Infrastructure:** `tasmee3/config.py`, `tasmee3/quran_text.py`, `tasmee3/model_manager.py`, `tasmee3/audio.py`, `tasmee3/asr.py`, `tasmee3/storage.py`, `tasmee3/__main__.py`
- **Comparison & Live Engine:** `tasmee3/engine/normalize.py`, `tasmee3/engine/align.py`, `tasmee3/engine/diacritics.py`, `tasmee3/engine/compare.py`, `tasmee3/engine/similar_verse.py`, `tasmee3/engine/live.py`
- **Web API & Frontend:** `tasmee3/api/app.py`, `tasmee3/static/index.html`, `tasmee3/static/styles.css`, `tasmee3/static/app.js`
- **Brand, Scripts & Config:** `requirements.txt`, `requirements-dev.txt`, `pyproject.toml`, `.gitignore`, `.github/workflows/ci.yml`, `tasmee3/data/ATTRIBUTION.md`, `README.md`, `scripts/*`, `tests/*`

---

## 2. Bugs Found & Fixed

| ID | Severity | File(s) | Bug Description | Fix Applied & Regression Test |
| :--- | :--- | :--- | :--- | :--- |
| **BUG-1** | **High** | `tasmee3/asr.py`, `tasmee3/model_manager.py` | Cached GGML model files matching `MODEL_SIZE_BYTES` were loaded by `QuranTranscriber._ensure_loaded()` without verifying SHA-256 at least once per session, meaning a same-size corrupted file on disk would not be caught. | Added one-time SHA-256 checksum verification inside `_ensure_loaded()` before loading `whisper.cpp`; corrupted files are deleted and raise `ModelChecksumError`. Verified by `test_corrupted_cached_model_raises_checksum_error_and_deletes_file`. |
| **BUG-2** | **High** | `tasmee3/engine/live.py` | `reconcile_with_full_transcription()` aborted silently whenever `len(full_expected_diffs) != len(self.slots)` — which happens whenever `align_words()` performs a 2-to-1 Uthmani split-merge (e.g., `فِى مَا` ↔ `فِيمَا` or `أَنْ لَا` ↔ `أَلَّا`). | Expanded each multi-word `WordDiff` back across its underlying `ReferenceWord` slots (`len(fw.expected.split())`) so reconciliation heals chunk-cut errors reliably even with 2-to-1 merges. Verified by `test_live_reconciliation_heals_errors_even_with_2to1_uthmani_merge`. |
| **BUG-3** | **High** | `tasmee3/engine/compare.py` | When a 2-to-1 Uthmani split-merge matched 2 expected words to 1 spoken word, `counts["correct"]` incremented by `1` instead of `len(exp_slice)` (`2`), causing `correct < total_expected_words` even on a `100.0` score with zero mistakes. | Incremented `counts["correct"]` (and low-confidence `uncertain`) by `max(1, len(exp_slice))`. Verified by `test_2to1_uthmani_split_merge_counts_equal_total_expected_words`. |
| **BUG-4** | **High** | `tasmee3/static/app.js` | Drill mode (`applyDrillStep()`) read `item.context_before`, whereas `GET /api/mistakes/drill` returns `lead_in_cue`, so the starting cue (`ابدأ من: «...»`) never displayed in the UI. | Updated `app.js` to read `item.lead_in_cue || item.context_before`. |
| **BUG-5** | **High** | `tasmee3/static/app.js`, `tasmee3/engine/live.py` | Pressing «لمّح لي» passed `data.hinted_word.expected` to the inline word detail inspector, whereas `hint_current_word()` returned `"text"`, causing the detail bar to display `الصحيح: —`. | Returned both `"text"` and `"expected"` from `hint_current_word()` and updated `app.js` to read `data.hinted_word.text || data.hinted_word.expected`. Verified by `test_hint_payload_has_expected_key_and_arabic_errors_and_brand_assets`. |
| **BUG-6** | **High** | `tasmee3/api/app.py` | `POST /api/check` ran `load_audio_bytes_float32()` and `asr.transcribe_array()` synchronously inside an `async def` route, blocking FastAPI's asyncio event loop for 5–15s during transcription. | Offloaded both decoding and blind ASR onto worker threads via `await anyio.to_thread.run_sync(...)`. |
| **BUG-7** | **Medium** | `tasmee3/engine/live.py` | (a) `process_chunk_words()`, `hint_current_word()`, `skip_current_word()`, and `append_audio_samples()` did not guard against `self.finished`, allowing a late in-flight request to mutate a finalized session. (b) `full_audio_parts` had no upper RAM cap for very long sessions. (c) Natural ayah-restart recap lookback only checked 3 words. | Guarded all mutators with `if self.finished: return`, added a 5-minute RAM cap (`MAX_FULL_AUDIO_SAMPLES`), and extended natural recap forgiveness up to 6 words. Verified by `test_live_session_guards_after_finish_and_caps_ram_audio_buffer` and `test_live_natural_ayah_restart_recap_is_unpenalized`. |
| **BUG-8** | **Medium** | `tasmee3/engine/similar_verse.py` | `SimilarVerseIndex.detect_slip()` did not strip optional leading Isti'adha or Basmala from `transcribed_text`, dragging F1 precision below `0.70` when a reciter recited them before slipping into a similar verse. | Stripped leading `ISTIADHA_WORDS` and (outside 1:1) `BASMALA_WORDS` before scoring candidate spans. Verified by `test_similar_verse_slip_works_with_leading_istiadha_and_basmala`. |
| **BUG-9** | **Medium** | `tasmee3/api/app.py` | Several `HTTPException(400)` routes leaked raw English `ValueError` / `AudioProcessingError` strings directly to Arabic UI users. | Replaced all user-facing HTTP 400 details with clear, friendly Modern Standard Arabic messages. Verified by `test_hint_payload_has_expected_key_and_arabic_errors_and_brand_assets`. |
| **BUG-10** | **Medium** | `tasmee3/static/app.js`, `tasmee3/static/styles.css` | (a) `URL.createObjectURL(blob)` was never revoked on repeated ayah playback (memory leak). (b) Tappable word `<span role="button">` lacked `Enter`/`Space` keyboard handling and `Escape` popover dismissal. (c) Non-live Test mode didn't display the elapsed timer on the Stop button. (d) Ayah medallions could orphan-wrap onto a new line in Firefox because `inline-flex` breaks after `\u00A0`. | Added `setAudioObjectUrl`/`clearAudioObjectUrl`, `bindWordActivation` (`Enter`/`Space`), `Escape` dismissal, elapsed timer on Test-mode Stop button, and `.ayah-end-pair { white-space: nowrap; }` wrapping final word + medallion together. |
| **BUG-11** | **Low** | `tasmee3/audio.py` | `ffmpeg` subprocess invocation had no timeout, risking an indefinite hang on a malformed audio upload. | Added `timeout=60` with clean `AudioProcessingError` handling. |
| **BUG-12** | **Low** | `tasmee3/engine/normalize.py`, `align.py`, `similar_verse.py` | Dead self-identity and duplicate tuples in `_UTHMANI_IMLAI_GROUPS` (`("انا", "انا")`, `("يانوح", "يانوح")`, `("ليله", "ليله")`, duplicate `("اليل", "الليل")`) and unused imports (`words_match`, `ReferenceWord`). | Removed all dead tuples and unused imports. |
| **BUG-13** | **High** | `tasmee3/engine/live.py` | Both `_deduplicate_overlap_and_self_correct()` and `reconcile_with_full_transcription()` did not check `slot.skipped_by_user`, allowing subsequent ayah-recap chunks or full-audio reconciliation to erase a mistake the user explicitly skipped via «تخطي» (caught by real-audio `scripts/simulate_live_mode.py`). | Guarded both self-correction healing and full-audio reconciliation with `not slot.skipped_by_user` so explicitly skipped errors stay preserved while natural recap words are still stripped without extra penalty. Verified by `test_live_reconciliation_preserves_explicitly_skipped_word` and passing `scripts/simulate_live_mode.py`. |

---

## 3. Privacy, Security & Integrity Audit

- **Audio Deletion:** Verified `load_audio_bytes_float32()` always deletes temporary files inside `finally:`; `save_recordings` defaults to `False`; live RAM audio buffer is cleared inside `finally:` on `/finish`, on `/cancel`, and on session TTL expiry.
- **Network Calls:** Audited every `http://` and `https://` URL across `tasmee3/`. The ONLY outbound network calls in the entire codebase are:
  1. `tasmee3/config.py:23-24` — one-time public Hugging Face GGML model download (no token needed, SHA-256 verified).
  2. `tasmee3/api/app.py` (`/api/listen`) — on-demand single-ayah MP3 download from EveryAyah only when the user explicitly clicks to listen.
  - Zero telemetry, zero analytics, zero external fonts, zero CDNs, zero trackers.
- **Secrets & `.gitignore`:** Confirmed zero API keys, tokens, or secrets anywhere in the repository. Verified `.gitignore` covers `.venv/`, `models/`, `*.bin`, `*.gguf`, `recordings/`, `*.wav`, `*.mp3`, `*.webm`, `*.ogg`, `*.m4a`, `tmp_eval/`, `*.db`, `.cache/`, and `SETUP_CHECK.md`.
- **Dependencies:** Pinned and minimal — 6 runtime packages in `requirements.txt` (`fastapi`, `httpx`, `numpy`, `python-multipart`, `pywhispercpp`, `uvicorn`) + `pytest` in `requirements-dev.txt`.

---

## 4. Honesty & Attribution Audit

- **No Tajweed Claims:** Verified UI footer, Settings strictness cards, and `README.md` plainly state Tasmee3 checks words and possible diacritics only, never judges tajweed rules, and does not replace a teacher.
- **Attribution:** Verified `tasmee3/data/ATTRIBUTION.md` and `README.md` accurately credit Tanzil Project (Uthmani v1.1 + metadata v1.0, CC BY 3.0), Tarteel AI (`tarteel-ai/whisper-base-ar-quran`, Apache-2.0), `whisper.cpp` / `pywhispercpp` (MIT), and Amiri Quran (SIL OFL 1.1).
- **Evaluation Numbers:** All numbers in `README.md` and `PROGRESS.md` come verbatim from offline `scripts/evaluate.py`, and non-professional human microphone benchmarks in noisy rooms remain honestly listed as *"not measured yet"*.

---

## 5. Deliberately Left As-Is (and Why)

- **Browser `ScriptProcessorNode` for 16 kHz WAV capture (`app.js`):** Although `AudioWorklet` is the newer Web Audio API, `ScriptProcessorNode` works uniformly across offline `http://127.0.0.1` browsers without needing a separate worklet bundle or CORS edge cases and introduces zero audible artifacts at 4096-sample buffers. Kept intentionally for simplicity and rock-solid Linux/Windows browser compatibility.
- **Whisper acoustic skips in Track A (`7 / 311 = 2.25/100` red false alarms):** The 3 remaining Track A errors (Alafasy 1:1 Basmala skip, Husary 2:4 `مِن قَبْلِكَ`, Husary 103:3 `ٱلصَّٰلِحَٰتِ`) originate in `whisper-base-ar-quran`'s acoustic decoder. We deliberately do **NOT** prompt Whisper with the expected ayah or relax matching rules to hide them, preserving strict blind-transcription honesty.
- **Legacy `scripts/verify_ui_and_screenshots.py`:** Kept as a historical Gate 5 reference script while `scripts/capture_new_screenshots.py` is the active verification harness.

---

## 6. Post-Review Verification & Before/After Benchmark Numbers

- **Automated Test Suite (`pytest -v`):** **46 / 46 passed** (up from 38; 8 new regression tests in `tests/test_review_regressions.py`), plus `node --check tasmee3/static/app.js` clean.
- **Real-Audio Live Mode Simulation (`scripts/simulate_live_mode.py`):** **Passed 100%** (Al-Fatiha 1:1–7 across 8 real audio chunks, mean chunk latency `1,541.6 ms`, RTF `0.14x–0.55x`, final report matched live state 1-to-1 including explicitly skipped mistake).
- **Gate 4 Offline Evaluation (`scripts/evaluate.py`, Before vs. After):**

| Metric | Before (Initial Gate 4) | After (Accuracy Fixes + Self Review) |
| :--- | :---: | :---: |
| **Track A — Layer 1 red word false alarms (311 words)** | `7 / 311 (2.25 / 100)` | **`7 / 311 (2.25 / 100)`** *(honestly unchanged — Whisper acoustic skips)* |
| **Track A — Yellow uncertain flags (311 words)** | `0 / 311 (0.00 / 100)` | **`0 / 311 (0.00 / 100)`** |
| **Track A — Layer 2 possible diacritic flags (normal)** | `5 / 311 (1.61 / 100)` | **`2 / 311 (0.64 / 100)`** *(−60%, 11/12 passages with 0 flags)* |
| **Track A — Layer 2 possible diacritic flags (strict)** | `5 / 311 (1.61 / 100)` | **`2 / 311 (0.64 / 100)`** *(−60%)* |
| **Track A — Mean score (normal mode)** | `97.79 / 100` | **`97.79 / 100`** |
| **Track B1 — Real spliced audio mistakes (8 cases)** | `7 / 8 (87.5%)` | **`7 / 8 (87.5%)`** |
| **Track B2 — Scripted text mistakes (20 cases)** | `20 / 20 (100.0%)` | **`20 / 20 (100.0%)`** |
| **Human microphone recitations (noisy rooms)** | Not measured yet | **Not measured yet** |

