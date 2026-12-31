# Progress Log — Tasmee3 (سمّع)

> **ملاحظة معمارية (v1.6.0):** الأقسام التاريخية من Gate 0 وحتى Mobile v1.0.1 أدناه تصف محرك Whisper القديم وليست المعمارية الحالية.
> الإصدار الحالي **v1.6.0** يعمل بمحرك **Golden Quran Tasmee Engine** على الجهاز (CC BY-SA 4.0، `model.tsm` غير معدّل) داخل Capacitor/Pyodide،
> ولا يشحن تسميعاً سحابياً. أحدث حالة مثبتة وأرقام الاختبارات والملفات هي في قسم **v1.6.0** في نهاية الملف وفي `REVIEW.md`.


## Gate 0 — Plan & Environment Inspection
- **Status:** Completed
- **Environment verified:**
  - OS: Linux (x86_64), CPU: Intel Core i7-1065G7 (8 threads), GPU: NVIDIA MX330
  - Python: `3.12.3`, pip: `24.0`, `venv`: available
  - Tools: `git 2.43.0`, `ffmpeg 6.1.1`, `gcc`, `g++`, `make`
  - Disk space: `698G` available
  - Microphone: ALSA capture hardware detected (`HDA Intel PCH / ALC256 Analog`)
- **Decisions documented:** Written in `DECISIONS.md` (FastAPI + local Arabic RTL web UI, `pywhispercpp` + GGML `q8_0` conversion of `tarteel-ai/whisper-base-ar-quran`, official Tanzil Uthmani XML text).
- **Next:** Gate 1 — set up virtual environment, verify Hugging Face GGML `q8_0` file URL and SHA-256 checksum, download model, download official Tanzil Quran text, and run blind transcription proof on 3 real Quran audio samples showing raw tashkeel output + per-word confidence.

## Gate 1 — Proof of Model
- **Status:** Completed & Verified (100% offline execution proven)
- **What was built & verified:**
  - Bundled official Tanzil Uthmani XML v1.1 (`tasmee3/data/quran-uthmani.xml`) and metadata (`tasmee3/data/quran-data.xml`), strictly validated at 114 surahs / 6,236 ayat (`tests/test_quran_text.py`: 3/3 passed).
  - Implemented `tasmee3/model_manager.py` downloading `ggml-whisper-base-ar-quran-q8_0.bin` (81,768,585 bytes) from Hugging Face (no token) and verifying SHA-256 `72194195f7d280adebec57acf2c6e01e209484322ec1cec21c275a3c0b1e3d77`.
  - Implemented `tasmee3/asr.py` with strictly blind `whisper.cpp` inference (`initial_prompt=""`, `no_context=True`, `no_timestamps=True`) and UTF-8 byte-stream token-probability reassembly via `_pywhispercpp`.
  - **Key finding & fix:** On >20s multi-ayah audio, default Whisper timestamp decoding skipped segments (e.g., skipping Al-Fatiha 1:1 and 1:3) because the fine-tuned model was trained on single-ayah utterances without timestamp tokens. Adding pure-NumPy RMS pause-based chunking (`split_audio_on_pauses`, 3–12s chunks at natural silent pauses) + `no_timestamps=True` resolved this cleanly.
- **Verified blind transcription proof (`scripts/prove_model.py`, offline):**
  1. **Al-Fatiha 1:1–4 (Husary, 20.51s):** `بِسْمِ اللَّهِ الرَّحْمَنِ الرَّحِيمِ الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ الرَّحْمَنِ الرَّحِيمِ مَالِكِ يَوْمِ الدِّينِ` (13/13 words, mean conf 0.9997)
  2. **Al-Ikhlas 112:1–4 (Alafasy, 13.32s):** `قُلْ هُوَ اللَّهُ أَحَدٌ اللَّهُ الصَّمَدُ لَمْ يَلِدْ وَلَمْ يُولَدْ وَلَمْ يَكُنْ لَهُ كُفُوًا أَحَدٌ` (15/15 words, mean conf 0.9952)
  3. **Al-Kawthar 108:1–3 (Husary, 22.52s):** `إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَانْحَرْ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ` (10/10 words, mean conf 1.0000)
- **Next:** Gate 2 — implement two-layer Arabic/Uthmani comparison engine (`normalize.py`, `align.py`, `diacritics.py`, `compare.py`) and comprehensive deterministic unit test suite.

## Gate 2 — Comparison Engine & Deterministic Unit Tests
- **Status:** Completed & Verified (`pytest`: 19/19 passed in 0.88s)
- **What was built:**
  - `tasmee3/engine/normalize.py`: full Arabic/Uthmani normalization (strips waqf signs `ۖ ۗ ۚ ۞ ۩` cleanly, unifies alef/ya/ta-marbuta/hamza, expands Uthmani dagger alef `ٰ`, `وٰ -> ا`, internal `ۦ`/`ۥ`, silent rounded-zero carriers `۟`, and all 773 Uthmani medial hamza-on-tatweel `ـٔ` occurrences while preserving genuine word distinctions like `مَٰلِكِ` vs `مَلِكِ`).
  - `tasmee3/engine/align.py`: global dynamic programming word aligner with similarity-weighted substitution costs and Uthmani 1-to-2 / 2-to-1 split-merge matching (`يَٰٓأَيُّهَا` <-> `يَا أَيُّهَا`, `أَلَّا` <-> `أَنْ لَا`, etc.).
  - `tasmee3/engine/diacritics.py`: Layer 2 letter-by-letter tashkeel comparator for Layer-1 matched words, always marking findings as `possible` (yellow), tolerating Uthmani idgham/ikhfa orthography and (in `normal` mode) ayah-end/waqf stopping sukun, with a `strict` mode option.
  - `tasmee3/engine/compare.py`: orchestrator combining Layer 1, Layer 2, Basmala/Isti'adha handling (required on Surah 1, absent on Surah 9, optional on Surahs 2–114), confidence honesty (low-confidence words marked yellow `uncertain`, never red), and 0–100 scoring.
- **Verified cases (`tests/test_normalize.py`, `tests/test_compare.py`):**
  - Exact Gate 1 blind ASR outputs (Al-Fatiha 1:1–4, Al-Ikhlas 112:1–4, Al-Kawthar 108:1–3): 100.0 score, 0 false alarms.
  - Missing, extra, and substituted word detection.
  - Repeated words and similar ayat (Al-Kafirun 109:1–6 with skipped Ayah 3, Ar-Rahman 55:13–16 repeated refrain).
  - Ayat al-Kursi (2:255, 50 words with multiple waqf marks & `يَـُٔودُهُۥ`): 100.0 score.
  - Basmala/Isti'adha rules (Surah 1 vs Surah 112 vs Surah 9).
  - Layer 2 normal vs strict mode and low-confidence yellow uncertainty classification.
- **Next:** Gate 3 — build FastAPI backend, Arabic RTL dark-mode web UI (browser 16 kHz WAV recording, hidden-text blur/reveal, first-run model download progress, settings, local SQLite history), CLI launcher, and API integration tests.

## Gate 3 — Full App (Backend, Arabic RTL Dark UI, History, Settings)
- **Status:** Completed & Verified (`pytest`: 23/23 passed; live real-model end-to-end API test: 100.0 score)
- **What was built:**
  - `tasmee3/api/app.py` & `tasmee3/__main__.py`: FastAPI backend + CLI launcher (`python -m tasmee3`) with endpoints for health, 114 surahs, ayah ranges, model download progress, settings, blind recitation checking (`/api/check`), and local SQLite history.
  - `tasmee3/static/{index.html,styles.css,app.js}`: zero-CDN offline Arabic RTL dark-mode UI with:
    - First-run Hugging Face model download banner with live progress bar and SHA-256 verification status.
    - Prominent no-tajweed & privacy notices.
    - Surah/ayah picker, hidden-text blur/reveal memorization mode (auto-reveals after check), big pulsing record button with pure-JS 16 kHz mono WAV encoder + live mic meter + audio file upload fallback.
    - Color-coded results view (green correct, red missing/substituted/extra, yellow uncertain/possible diacritics), clickable per-word detail inspector, raw blind transcription disclosure, score ring, and retry button.
    - Local settings tab (normal/strict diacritic mode, confidence threshold slider, auto-hide toggle, save-recordings opt-in OFF by default) and local session history tab.
  - `tests/test_api.py`: 4 integration tests covering RTL offline HTML, surahs/ayat, 503 missing-model guard, settings, privacy temp-file cleanup, and history CRUD.
- **Next:** Gate 4 — run real-reciter false-alarm evaluation (EveryAyah, 2 reciters, ~310 words) and deliberate-mistake detection tests (real audio edits + scripted text suite), and record honest numbers.

## Gate 4 — Honest Evaluation & UI Redesign
- **Status:** Completed & Verified (`pytest`: 23/23 passed; offline `scripts/evaluate.py` completed)
- **Track A — Correct Recitations (12 EveryAyah passages, 2 reciters: Husary & Alafasy, 311 total words, blind ASR):**
  - **Layer 1 red false alarms:** `7 / 311` (**2.25 per 100 words**) — 9/12 passages scored 100.0 with 0 red errors (including Al-Fatiha Husary 29/29, Ayat al-Kursi 50/50, Ad-Duha 40/40, Al-Kafirun 26/26). Remaining 7 were real ASR quirks: 4 missing leading Basmala words on Alafasy 1:1–7, 2 substituted words on Husary 2:4 (`مِن قَبْلِكَ`), 1 dropped `ال` on Husary 103:3 (`ٱلصَّٰلِحَٰتِ`).
  - **Yellow uncertain flags:** `0 / 311` (**0.00 per 100 words**).
  - **Layer 2 possible diacritic flags:** `5 / 311` (**1.61 per 100 words**) in both normal and strict modes.
  - **Mean score (normal mode):** **97.79 / 100**.
- **Track B1 — Real Audio Deliberate Mistakes (8 spliced EveryAyah recordings, blind ASR):**
  - **7 / 8 detected (87.5%)**: 4/4 missing ayat (100%), 2/2 substituted ayat (100%), 1/2 extra repeated ayat (50% — Whisper deduplicated an immediate identical repetition of `اللَّهُ الصَّمَدُ` inside one chunk).
- **Track B2 — Scripted Text Deliberate Mistakes (20 cases):**
  - **20 / 20 detected (100.0%)**: 5/5 missing, 5/5 extra, 5/5 substituted, 5/5 diacritic mistakes.
- **UI Redesign Completed:**
  - Bundled `Amiri Quran` (`tasmee3/static/fonts/AmiriQuran-Regular.ttf`, 134 KB, SIL OFL 1.1) locally for offline Mushaf typography.
  - Added polished Light Mode + Dark Mode with responsive phone/desktop layout, centered big red round «سمّع» button (pulsing + elapsed timer + «إيقاف» + friendly Arabic mic permission errors), score progress bar, red strikethrough on missing/substituted/extra words, «سمّع تاني» and on-demand «اسمع الآية صح» (`/api/listen`), and single-sentence Arabic descriptions for Normal vs. Strict diacritic modes.
- **Next:** Gate 5 — launch the live app, verify end-to-end in a real browser, capture light/dark/results screenshots into `docs/screenshots/`, write bilingual Arabic + English `README.md`, and verify repo size & CI readiness.

## Gate 5 — Publish Prep, Live UI Verification & Screenshots
- **Status:** Completed & Verified (ready for user review — no git commit/push performed)
- **Live UI & Visual Verification:**
  - Verified live FastAPI server + real GGML model + real audio end-to-end checks (`POST /api/check` -> `94.4/100` on Al-Baqarah 2:1–5 and `84.6/100` on Al-Fatiha missing-ayah test).
  - Fixed light-mode paint flicker (synchronous inline theme script in `<head>` before stylesheet) and added server-side initial boot hydration for zero-flicker rendering.
  - Captured and visually inspected 4 real headless-Firefox screenshots:
    - `docs/screenshots/main-dark.png` (Dark Mode main screen with blurred memorization text & red «سمّع» button)
    - `docs/screenshots/main-light.png` (Light Mode main screen)
    - `docs/screenshots/results-dark.png` (Dark Mode results view with Amiri Quran font, score bar, green/red-strikethrough/yellow words, legend, «سمّع تاني» & «اسمع الآية صح»)
    - `docs/screenshots/results-light.png` (Light Mode results view)
- **Publish Readiness:**
  - Bilingual Arabic + English `README.md` with honest Gate 4 evaluation numbers and explicit no-tajweed disclaimer.
  - `LICENSE` (MIT), `tasmee3/data/ATTRIBUTION.md` (Tanzil CC BY 3.0, Tarteel AI Apache-2.0, Amiri Quran OFL 1.1), `.gitignore`, pinned `requirements.txt` & `requirements-dev.txt`, and `.github/workflows/ci.yml`.
  - All 23 unit & API tests pass offline.
- **Stopped here for user approval** before any Git initialization, commit, or GitHub push.

## Live Recitation Mode («الوضع المباشر»)
- **Status:** Completed & Verified (`pytest`: 29/29 passed; real-audio chunked simulation passed 100%)
- **What was built:**
  - `tasmee3/engine/live.py`: progressive pointer aligner (`LiveRecitationSession` & `LiveSessionManager`) with hidden unreached words, one-by-one green reveal, red underline + held pointer on substituted/extra words, lookahead missing-word detection, single-alert-per-word guarantee (`alert_played`), silent yellow handling for low-confidence & diacritic flags, «تخطي» skip support, and 1-to-1 matching `finalize_report()`.
  - `tasmee3/api/app.py` & `tasmee3/storage.py`: `/api/live/start`, `/api/live/{id}/chunk` (non-blocking worker thread), `/api/live/{id}/skip`, `/api/live/{id}/finish`, and `live_alert_sound` local setting.
  - `tasmee3/static/{index.html,styles.css,app.js}`: «الوضع المباشر» toggle switch, progressive live board with masked placeholders (`•••`), green revealed words, red underlined mistakes, «بيسمع...» indicator, «تخطي» button, pause-aware non-blocking chunk uploader with resilient chunk-failure handling, and pure WebAudio soft alert sound (+ Settings toggle & test button).
  - `tests/test_live.py` (6 tests) & `scripts/simulate_live_mode.py` (real-audio end-to-end chunked simulation).
- **Verified simulation & measured chunk latency (offline CPU, Al-Fatiha 1:1–7, 8 real audio chunks):**
  - Green progressive reveal (4/29 -> 8/29), deliberate Ayah 3 skip detected (`missing`, red underline, alert=True once), deliberate wrong word held pointer at 13/29 (`substituted`, red underline, alert=True once), repeated wrong word held pointer with `alert=False` (no duplicate beep), «تخطي» advanced pointer to 14/29, final report matched live state 1-to-1 (`score=89.7`, `correct=26, missing=2, substituted=1, extra=0`, `audio_deleted=True`).
  - **Chunk latency:** min `1,310.5 ms`, mean `1,491.3 ms`, max `1,804.3 ms` (RTF `0.12x–0.54x`, mean audio chunk `6.02s`).
- **Screenshots:** `docs/screenshots/live-mode-dark.png` and `docs/screenshots/live-mode-light.png`.
- **Known limitations:** 3–5s chunk-based feedback latency (not sub-second streaming); rare mid-word cut if reciting >4.8s with zero pauses; automatic skip lookahead bounded to 4 words; live human microphone sessions in noisy rooms not measured yet.

## Five Recitation Features & Mushaf Page UI Redesign
- **Status:** Completed & Verified (`pytest`: 34/34 passed; real blind-ASR end-to-end verification + 8 live headless-Firefox screenshots visually verified)
- **What was built & verified:**
  1. **Tap a mistake to hear it right:** Clicking any red/yellow/gold word in live mode or the final report displays expected vs. heard words and plays on-demand single-ayah audio via `/api/listen`.
  2. **Hint button («لمّح لي» / «تلميح»):** `POST /api/live/{id}/hint` reveals only the next word in gold, stays marked `hinted` in the final report (transparent `-0.35` deduction), verified in unit tests and live screenshot (`docs/screenshots/live-hint-light.png`).
  3. **«أخطائي» page & «تدرّب على أخطائي» drill mode:** SQLite `mistakes` table + `/api/mistakes` + `/api/mistakes/drill` starting 3 words before each recurring mistake with text hidden; verified in tests and screenshots (`docs/screenshots/mistakes-dark.png`, `docs/screenshots/mistakes-light.png`).
  4. **3 Strictness levels (`خفيف` / `عادي` / `صارم`):** Full backend, live pointer-lock behavior in `strict` mode, settings UI with single-sentence Arabic descriptions and explicit no-tajweed statement; verified in `tests/test_features.py`.
  5. **Similar-verse slip detection (`tasmee3/engine/similar_verse.py`):** Verified on Al-Falaq vs. An-Nas (both unit test and real blind-ASR Alafasy audio) and Al-Baqarah 2:3–5 vs. Luqman 31:4–5, plus negative honesty tests ensuring zero false claims; screenshot saved at `docs/screenshots/similar-slip-dark.png`.
  6. **Printed Mushaf Page UI Redesign:** Warm cream paper light mode (`docs/screenshots/mushaf-light.png`), deep green-charcoal dark mode (`docs/screenshots/mushaf-dark.png`), zero-jump empty line placeholders with visible decorated ayah medallions (`docs/screenshots/mushaf-hidden-light.png`), live mid-recitation highlights + live bottom status bar (`docs/screenshots/live-mode-dark.png`), and mobile-first 5-button bottom action dock.

## Real-Mic Accuracy Fixes (Al-Baqarah 2:1–5) & Modern Continuous Mushaf UI Redesign
- **Status:** Completed & Verified (`pytest`: **38/38 passed** in `10.02s`; offline `scripts/evaluate.py` re-run; 16 light & dark screenshots captured and visually inspected)
- **Part A — Accuracy Investigation & Fixes (Real-Mic Session #3, Al-Baqarah 2:1–5):**
  - **Root causes identified from `~/.local/share/tasmee3/history.db` (Session #3, `score=83.3`, `C=30 M=3 S=3 D=1`):**
    1. Non-overlapping `4.8s` live chunks cut `رَزَقْنَاهُمْ يُنْفِقُونَ` (`رَزَقْنَا` only) and `بِمَا أُنْزِلَ` (`بِمَاءٍ | مَا أُنْزِلَ`).
    2. Old greedy pointer-hold aligner locked on `الصَّلَاوَاتِ` vs `ٱلصَّلَوٰةَ`, discarded the cleanly recited `وَمِمَّا`, and jumped 4 words to `وَٱلَّذِينَ`, marking 3 consecutive words missing.
    3. No full-recording reconciliation before finalizing live sessions.
    4. `extract_letter_clusters` in `tasmee3/engine/normalize.py` overwrote `ل`'s sukun with `ٔ`'s fatha on `وَبِٱلْـَٔاخِرَةِ`.
  - **Fixes implemented & tested:**
    - `0.85s` live audio chunk overlap + backend 1–4 word boundary overlap deduplication & unpenalized self-correction healing.
    - Non-blocking global DP window alignment (`_process_flowing_dp_chunk`) in `light`/`normal` modes (red underline + single alert, keeps advancing without blocking; `strict` mode retains pointer-lock).
    - RAM-only full-audio reconciliation on `/api/live/{id}/finish` (always cleared in `finally:`) so chunk-cut dropped phrases are healed before finalizing.
    - Fixed `HAMZA_ABOVE` (`U+0654`) handling in `extract_letter_clusters`.
    - Added regression tests (`tests/test_live.py`: 10 tests, `tests/test_features.py`: 5 tests) covering exact Al-Baqarah 2:1–5 non-blocking flow, overlapping chunk boundaries scoring `100.0`, unpenalized self-correction, full-audio reconciliation, and `وَبِٱلْـَٔاخِرَةِ` diacritics.
  - **Re-run Gate 4 Evaluation (offline, honest unrounded numbers):**
    - Track A (12 EveryAyah passages, 311 expected words):
      - **Layer 2 possible diacritic false alarms dropped 60%: `5/311 (1.61/100)` → `2/311 (0.64/100)`** in both normal and strict modes (11/12 passages now have 0 diacritic false alarms).
      - Layer 1 red word false alarms: **`7/311 (2.25/100)`** (unchanged — 3 acoustic ASR quirks on Alafasy 1:1 Basmala [4], Husary 2:4 `مِن قَبْلِكَ` [2], Husary 103:3 `ٱلصَّٰلِحَٰتِ` [1]).
      - Yellow uncertain flags: **`0/311 (0.00/100)`**. Mean score: **`97.79 / 100`**.
    - Track B1 (8 real spliced audio mistakes): **`7/8 (87.5%)`**.
    - Track B2 (20 scripted text mistakes): **`20/20 (100.0%)`**.
- **Part B — Modern Continuous Mushaf UI Redesign & Visual Iteration:**
  - Replaced boxy word chips in Results View with continuous justified Mushaf text using text color and underlines only + inline ayah medallions glued via `.ayah-end-pair { white-space: nowrap; }`.

## Modern Quran.com-Style Mushaf Reader, Logo Identity & Full Self Code Review
- **Status:** Completed & Verified (`pytest`: **46/46 passed**; `simulate_live_mode.py`: **passed 100%**; `evaluate.py`: **re-run & verified**; all brand assets & final screenshots captured and inspected)
- **Quran.com-Inspired Modern Reader & Clean Home Screen:**
  - Single centered `720px` flowing Mushaf column, large `Amiri Quran` (`2.25rem`, `line-height: 2.55`), justified lines, inline medallions glued via `.ayah-end-pair { white-space: nowrap; }`, zero boxes/chips around words.
  - Authentic Tanzil Juz & Madinah Mushaf Page metadata (`1..30`, `1..604`) parsed from `tasmee3/data/quran-data.xml` and shown in the minimal sticky topbar alongside the Surah/Ayah dropdown and 3 clean icon buttons (Hide/Show, Theme, Settings).
  - Clean Home screen with brand lockup, single live Surah search/pick bar + quick chips, "Continue where you left off" card, and conditional "Today's review" card.
  - Slim floating bottom bar (`تلميح`, big round red `سمّع/إيقاف`, `لمّح لي`, `تخطي`, `قلت / التالية`).
- **Logo Design & Full Brand Integration:**
  - Hand-built 3 distinct geometric SVG concepts in `docs/logo-concepts/` (`concept-a-mushaf-wave.svg`, `concept-b-seen-mushaf.svg`, `concept-c-rub-wave.svg`) and visually inspected all 3 at `160/64/32/16px` (`docs/logo-concepts/concepts-comparison.png`).
  - Selected **Concept C (Rub el Hizb Mushaf Medallion + 3-Bar Recitation Wave)** for clearest Quranic + voice meaning and razor-sharp 16px favicon legibility.
- **Full End-to-End Self Code Review (`REVIEW.md`):**
  - Read every source, engine, API, storage, frontend, script, and test file end-to-end; found and fixed **13 real bugs**; added 8 dedicated regression tests (`tests/test_review_regressions.py`), bringing total suite to **46/46 passing**.

## Aged-Leather Brown + Gold Identity & Light-First Default Theme
- **Status:** Completed & Verified (`pytest`: **46/46 passed**; fresh-profile default + all 19 light & dark screenshots visually inspected)
- **What changed & verified:**
  - Unified CSS tokens in `tasmee3/static/styles.css`: Light Mode warm white-cream (`#fbf8f3`) + aged-leather brown (`#6b4423`) + Mushaf gold (`#b48428`); Dark Mode deep warm brown-charcoal (`#16120f`) + saddle-brown buttons (`#8c5628`) + caramel-brown readable text (`#d9a46c`), keeping red underlines, amber dashed underlines, gold hints, and beige next-word highlights clearly distinguishable.
  - Recolored all SVG brand masters (`icon.svg`, `icon-dark.svg`, `logo.svg`, `logo-dark.svg`) and regenerated `favicon.ico`, `favicon-{16,32,192,512}.png`, `app-icon.png`, `docs/brand/readme-header.png`, `docs/brand/og-preview.png`, and `docs/screenshots/browser-tab-favicon.png`.
  - Verified Light-by-default on first open using a brand-new empty Firefox profile (`docs/screenshots/fresh-default-home.png` = `100,078 bytes`, byte-for-byte identical to `home-light.png`) and verified `test_api.py` checks `data-theme="light"`.
  - Visually inspected all 19 screenshots across Home, Mushaf, Hidden, Live, Hint, Results, Mistakes, History, Settings, and Similar-Verse Slip in both Light and Dark modes.

## Published on GitHub (`v0.1.0`)
- **Status:** Published & Verified
- **Repository URL:** https://github.com/mobadawyx4/tasmee3-quran (`PUBLIC`, MIT License, all 9 topics configured)
- **Release URL:** https://github.com/mobadawyx4/tasmee3-quran/releases/tag/v0.1.0
- **GitHub Actions CI:** Passing on both **Python 3.11** and **Python 3.12** (fixed Python 3.11 NumPy marker `numpy==2.4.6; python_version < "3.12"` in `ca80fd8`, verified green on run `52577975428`).
- **Clean-Clone Quick-Start Verification:** Cloned from GitHub into a fresh `/tmp` directory, created `.venv`, installed pinned `requirements.txt` & `requirements-dev.txt`, ran `pytest -v` (**46/46 passed**), and verified `python -m tasmee3 --no-browser` health endpoint (`status=ok`, `114` surahs, `6236` ayat, Light default theme).
- **Live GitHub Page Verification:** Confirmed HTTP 200 rendering of all 9 embedded README images (logo header + 8 brown/white screenshots), green CI badge (`passing`), MIT license detection, description, and all 9 topics.
- **Final Repository Size:** `4.8 MB` tracked working tree (`2.56 MiB` compressed Git push; zero model weights, recordings, caches, or secrets).

## Adhkar («الأذكار») & Daily Wird Integration
- **Status:** Completed & Verified (`pytest`: **50/50 passed**; `node --check`: clean; all 11 Light/Dark screenshots captured & visually inspected)
- **Authentic Open-Source Content (`tasmee3/data/hisn-al-muslim.json`, 189 KB):**
  - Bundled verbatim from [`asellam/HisnElMuslim`](https://github.com/asellam/HisnElMuslim) (`commit 872764c`, **MIT License**), recorded in `tasmee3/data/ATTRIBUTION.md` and `README.md`. Zero invented or altered text.
  - `tasmee3/adhkar.py` strictly validates all **12 curated Hisn al-Muslim categories** (**154 adhkar** from 133 source chapters): أذكار الصباح (24), أذكار المساء (22), أذكار النوم (15), أذكار الاستيقاظ (4), أذكار بعد الصلاة (8), المسجد والبيت والخلاء (12), أذكار السفر (10), أذكار الطعام (8), أذكار الوضوء (4), أدعية الكرب والهم (10), الرقية الشرعية (8), وأذكار متنوعة (29).
- **Experience & Persistence:**
  - Clean 12-category grid (`docs/screenshots/adhkar-categories-{light,dark}.png`) in the warm brown/gold/cream identity.
  - Calm single-card reading screen (`docs/screenshots/adhkar-reader-{light,dark}.png`) with large `Amiri Quran` typography, virtue/source references, circular SVG tap-to-count progress ring (`٣٣ → ٠`), swipe/keyboard navigation, vibration-free completion state (`docs/screenshots/adhkar-complete-{light,dark}.png`: «أكملت أذكار الصباح ✓»), and local daily SQLite persistence (`adhkar_daily_progress`) resuming where the user stopped.
- **Daily Wird, Streak & Local Reminders:**
  - Home screen Daily Wird card (`docs/screenshots/home-{light,dark}.png`) showing Morning/Evening completion based on local time + consecutive full-wird day streak counter.
  - Optional local browser notification reminders in Settings (`docs/screenshots/settings-{light,dark}.png`, OFF by default, morning/evening `HH:MM` times, zero external server).
- **Tests:** `tests/test_adhkar.py` (4 comprehensive test suites covering verbatim corpus integrity, counting/clamping/resume/reset, multi-day streak calculation + gap reset, reminder settings validation, and zero vibration calls) — full suite **50/50 passed**.

## Quran Daily Wird («الورد القرآني»), Mushaf Pages & Khatmah
- **Status:** Completed & Verified (`pytest`: **54/54 passed**; `node --check`: clean; 6 Light/Dark screenshots captured, palette-optimized & visually inspected)
- **Backend & Mushaf Pages:**
  - `tasmee3/quran_text.py`: parses Tanzil Juz/Page metadata into 604 Madinah pages and 30 juz, exhaustively verified contiguous over all 6,236 ayat (page 1 = 1:1–1:7, page 604 = 112:1–114:6; 4 pages straddle juz boundaries: 62, 121, 201, 502). Added `get_page_range`, `get_page_ayat`, `get_ayah_page`, `get_surah_start_page`, `list_juz_start_pages`, plus `start_juz`/`start_page` on surah listings.
  - `tasmee3/storage.py`: new local SQLite tables `quran_daily_progress`, `quran_bookmark`, `quran_khatmah`; settings for goal mode (`pages`/`khatmah`), daily pages (default 5), khatmah days (30/60/90, default 30), and local reminder (OFF by default, ~18:00). Implements unique-pages-per-day progress, automatic/day-manual completion, consecutive-day streak (preserving active streak through an in-progress day), exact page+ayah bookmark, bookmark advance on marking read, active khatmah unique-page tracking, pace-based estimated finish date, completed-khatmah count, and new-khatmah reset only after completion.
  - `tasmee3/api/app.py`: `GET /api/quran/wird`, `GET /api/quran/page/{page}`, `POST /api/quran/bookmark`, `POST /api/quran/read`, `POST /api/quran/complete`, `POST /api/quran/khatmah/new`; boot payload now includes `quran_wird`, `initial_quran_page(_data)` and `?view=quran&page=` deep-linking; `PATCH /api/settings` validates the new Quran fields.
- **Frontend:** New `view-quran` with dashboard (today progress, «أكملت ورد اليوم», streak, khatmah summary/percentage/remaining/estimated finish/completed count/new-khatmah button), Mushaf page sheet rendered with `Amiri Quran`, highlighted bookmark ayah (tap any ayah to bookmark exact stopping place), prev/next, surah/juz/page jump, font-size stepper persisted in localStorage, mark/unmark page read, and local browser reminder scheduler. Home screen now pairs the existing Adhkar wird card with a new Quran wird card (goal, progress bar, streak, «أكمل من حيث توقفت» button + bookmark surah/page/juz); Settings adds goal mode/pages or khatmah duration and local reminder controls.
- **Screenshots:** `docs/screenshots/quran-wird-light.png`, `docs/screenshots/quran-wird-dark.png`; refreshed `docs/screenshots/home-{light,dark}.png` (both daily wird cards) and `docs/screenshots/settings-{light,dark}.png` (Quran settings block). Compression script `scripts/capture_quran_screenshots.py` keeps PNGs palette-optimized (~52 KB each).
- **Tests:** `tests/test_quran_wird.py` covers full 604-page/30-juz contiguity & boundaries, page API payload/bismillah handling, daily progress, automatic + manual completion, streak/best-streak/gap reset, bookmark save/restore/validation/advance, khatmah math (30/60/90 targets, pace estimate), completed-khatmah count and new-khatmah guard (409), boot payload, and settings validation. Full suite **54/54 passed**.
- **Honest limitations:** Local browser reminders fire only while the app tab is open; the Mushaf uses Tanzil's Madinah page metadata (no page-specific decorative frames); khatmah progress counts unique pages marked read in the active khatmah and does not regress when a page is unmarked from a single day.

## Quran Reader UX Polish — Mushaf-Style Page Turning, Jump Sheet & Wird Bottom Bar
- **Status:** Completed & Verified (`pytest`: **54/54 passed**; `node --check tasmee3/static/app.js`: clean; light/dark desktop + light/dark mobile screenshots captured, palette-optimized, and visually inspected)
- **Layout & Navigation:**
  - Replaced the dashboard-heavy Quran view with a full-height mushaf surface (`100dvh` flex layout): one slim topbar showing surah name («سورة …»), «صفحة X من ٦٠٤» and juz, back/settings/theme icon buttons, and a compact **«الانتقال»** pill button.
  - Page turning in true RTL mushaf direction: large invisible edge tap zones (left edge = next page, right edge = previous), floating ‹ › SVG arrows that brighten on hover/touch, horizontal touch swipe (left = next, right = previous) that ignores vertical scrolling, and keyboard arrows + PageUp/PageDown. Page HTML is cached/prefetched (current ±1) with request sequencing and a subtle direction-aware slide/fade — no loading guard that drops rapid turns and no full-view flash.
  - **«الانتقال»** bottom sheet (desktop centered modal): live search by Arabic/transliterated surah name (diacritic-insensitive), surah number, page number, or juz («صفحة ٥٠» / «جزء ٣»), 30-juz chip grid, 114-surah chip grid with current highlight, direct page-number jump, and font-size −/+ stepper (default `1.65rem`, persisted in `localStorage`).
  - Bottom bar anchored to the viewport: one clear primary button **«علّم الصفحة كمقروءة»** that marks the page read and auto-advances to the next page, paired with a thin today-progress bar and «X من Y صفحات» label that opens the wird/khatmah summary sheet (previous dashboard cards, streak, khatmah stats, new-khatmah action, bookmark summary, attribution).
  - Gold bookmark ribbon pinned to the top of the page when the saved bookmark lies on the current page, plus the existing highlighted ayah marker; tapping any ayah still saves the exact bookmark (now queued serially with page-change bookmark saves to prevent out-of-order overwrites).
  - Short pages center gracefully in the full-height page frame; long pages start at the top and scroll inside the page without clipping the top; the bottom hint remains at the foot of the page. Responsive rules cover desktop, tablet, 680px, and narrow 380px phones, plus reduced-motion and touch-hover behaviors.
- **Screenshots:** Regenerated `docs/screenshots/quran-wird-{light,dark}.png` (1240×900) and added `docs/screenshots/quran-wird-mobile-{light,dark}.png` (390×844); refresh of `home-*` and `settings-*` kept in sync. All optimized to 128-color palette PNGs (~43–77 KB each; screenshots total ~1.1 MB, tracked repo ~6.3 MB).
- **Verification:** `pytest` 54/54 passed; `node --check` clean; visually inspected desktop light/dark, mobile light/dark, short page 604, page 2, jump modal (desktop + mobile dark), and wird summary modal; temporary visual-check hook removed before commit.
- **Backend:** Unchanged (all existing endpoints, SQLite schema, and tests preserved).

## Performance, One-Command Installers & Native Desktop App
- **Status:** Completed & Verified (`pytest`: **58/58 passed**; `node --check`: clean; Linux desktop launched from the installed `.desktop` entry; Windows packaging/installer workflow added for CI)
- **Honest Before/After Performance (same machine, same model, ASR remains strictly blind — no expected-text prompt):**
  - Backend startup time-to-health median: **3865.1 ms → 1118.6 ms** (6 alternating runs, `/tmp/opencode/bench_ttfhealth.py`).
  - Live simulation mean per-chunk latency: **1528.2 ms → 1338.4 ms** (same final score 89.7).
  - Browser benchmark (median of 5 runs): transfer **91 KB → 19 KB**, DOM nodes **1463 → 857**, Quran open **416 → 379 ms**, FCP **236 → 220 ms**, boot interactive **260 → 254 ms**, adhkar open **80 → 66 ms**; page turns unchanged within noise. Implemented via lazy `SimilarVerseIndex`, fast slip guard, model warm-up daemon thread, in-memory PCM16 WAV fast path, backend caches, gzip, and versioned immutable static assets.
- **Packaging & Install Routes Verified:**
  - `install.sh` (Linux/macOS): Python 3.11+ discovery, isolated venv at `~/.local/share/tasmee3/venv`, deps, model download/SHA-256 verification with progress, `tasmee3` + `tasmee3-desktop` commands, colored hicolor icons (16/32/48/64/128/192/512), menu entry «سمّع (Tasmee3)» (`Categories=Education;`), trusted executable desktop shortcut. Re-running is idempotent.
  - Clean `pip install <repo>` and `pipx install <repo>` verified in fresh environments (`tasmee3 --help`, server health, gzip root, versioned assets, fonts/API all reachable).
  - Windows: `install.ps1` / `install.bat` create venv, model download, `tasmee3.cmd`, Desktop + Start Menu shortcut `سمّع.lnk`; `.github/workflows/windows.yml` builds `Tasmee3.exe` with PyInstaller, smoke-tests it, zips `Tasmee3-Windows-x64.zip`, and attaches it to tagged releases. Executed on `windows-latest` CI.
- **Linux Desktop App Verified on Real Cinnamon/Mint Session:**
  - Installed into real home: menu entry in `~/.local/share/applications/tasmee3.desktop` (validated with `desktop-file-validate`), desktop shortcut `~/Desktop/سمّع.desktop` executable with `metadata::trusted=true`, icons at all 7 hicolor sizes.
  - Launched via `gtk-launch tasmee3`: starts server only if `/api/health` is not already healthy, reuses existing healthy server on repeat launch (no duplicate process/window), opens dedicated Chrome `--app` window with its own profile and `StartupWMClass=Tasmee3`, no browser chrome and no translate popup. Closing the window leaves server and SQLite data intact; `tasmee3-desktop --stop` / desktop Stop action cleanly stops server + app windows.
  - End-to-end UI verified in the real app window via CDP with zero console errors: model ready banner hidden, adhkar 12 categories loaded, Quran wird page rendered (1187 chars on page 5), Al-Fatiha reader rendered (50 word spans), microphone permission granted and `getUserMedia` live on a real input device, live recitation started. Missing-model first-run path verified with isolated `TASMEE3_MODEL_DIR` on port 8766: banner and «تحميل النموذج» button shown, record disabled.

## Live-Mode Reliability Fixes (Multi-Mistake Beeps, Self-Correction, الضالين)
- **Status:** Completed, committed and pushed on `main` (`7168a82`); full pytest suite and `node --check tasmee3/static/app.js` pass.
- Each newly detected mistake (missing/substituted/extra) beeps exactly once immediately, including multiple new mistakes in one chunk — no repeated beep for the same word.
- Self-correction is detected, beeps once, then turns green with the silent note «صححتها بنفسك»; the pointer moves forward monotonically without freezing, jumping back, or blocking recitation.
- Al-Fatiha الضالين (long madd) recognition/alignment fixed so clear recitation is marked correct and skipping/mispronunciation triggers a beep; ASR remains strictly blind (`initial_prompt=""`).

## Mobile Apps — Android (shareable signed APK + AAB) and iOS (Capacitor 9)
- **Status:** Android signed release APK + AAB built; iOS Xcode/SPM project ready for macOS signing; browser E2E smoke suite green.
- **Architecture:** `mobile/` wraps the existing static SPA (`mobile/www` generated by `scripts/build-web.mjs` with `src/www/bootstrap.js` + `mobile.css`) in Capacitor 9.2.1. The original FastAPI backend runs offline in-page in Pyodide 0.28.3; `window.fetch('/api/*')` is bridged to it via `src/py/mobile_runtime.py`. The bundled `ggml-whisper-base-ar-quran-q8_0.bin` model runs on-device through a forked native Capacitor plugin (`plugins/tasmee-whisper`) linking whisper.cpp v1.9.1 (Android NDK JNI + iOS xcframework). SQLite history/settings persist in IndexedDB; `/api/listen` fetches everyayah MP3s on demand, caches them (160 MB LRU), and plays via `@capgo/capacitor-native-audio` for background/lock-screen audio; `@capacitor/browser` opens update downloads; `@capacitor/app` handles predictive-back; StatusBar/Network/SplashScreen/Preferences/Filesystem/AudioSession plugins wired.
- **Assets & native config:** Generated launcher icons, adaptive foreground/background, and exact-aspect portrait/landscape splash screens from brand artwork (`scripts/generate-assets.py`, `mobile/assets/generated/`), applied by `scripts/apply-native.mjs` along with Android permissions/features (`RECORD_AUDIO`, foreground media playback, notifications, `largeHeap`, predictive back), Arabic app name «Same3 (سمع)», and iOS `NSMicrophoneUsageDescription`, `UIBackgroundModes=audio`, `ITSAppUsesNonExemptEncryption=false`, localizations.
- **Automated browser E2E:** `mobile/scripts/smoke-test.mjs` passes all checks in headless Chrome: offline Pyodide boot, `/api/check` WAV + MP3 conversion, SQLite persistence across reload, `/api/listen` online/cache/offline 503, live start/mode/chunk/hint/skip/finish/cancel, native mocks (SplashScreen, StatusBar theme sync, NativeAudio play/complete/pause cleanup, custom player bar, network toast, Android back), and in-app update banner/manual check/up-to-date/offline behavior.
- **In-app update check (Android):** On launch (1.2 s after UI ready) and via Settings → «التحقق من وجود تحديث», compares `App.getInfo()` version against the latest GitHub Release of `mobadawyx4/tasmee3-quran` that has asset `Tasmee3-Android.apk`. Newer version shows dismissible Arabic banner «يوجد تحديث جديد» (new/current version, size, in-place install note) with «تحميل التحديث» opening the APK URL in the system browser. Offline launch is silent; manual offline/up-to-date states are explained; no forced update.
- **Signing & versioning:** Local release keystore `mobile/android/tasmee3-release.jks` + ignored `mobile/android/keystore.properties` (alias `tasmee3`, RSA 4096, 10,000 days). `scripts/build-android-release.mjs` (`npm run release:android`) syncs web/assets, applies versions, builds signed release APK + AAB into `mobile/builds/`; `scripts/bump-version.mjs` increments semver + `androidVersionCode` + iOS build number. Keystore handling and release checklist documented in `mobile/README.md`.
- **Release:** Initial Android release **v1.0.0 (versionCode 1)** published on GitHub Releases with asset `Tasmee3-Android.apk` (135,199,185 bytes (128.9 MiB), SHA-256 `dc11714b0f281d8afbe50ee8c8465d486e6e6ca7c9ba993fffda2588297e2b21`, signed with release key cert SHA-256 `79f58834a8eb8dca605aedfce0bbc7aaa056d2c484784a9d3d990ad13dd68ee4`); stable link `https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk`.
- **Honest limitations / external requirements:** Android on-device/emulator runtime test and iOS/macOS build could not be executed in this environment (no `/dev/kvm`, no macOS/Xcode); verified via Android Gradle debug + signed release builds, APK content/signature inspection, headless Chrome E2E, and static iOS project checks. Google Play Console account + Play signing and Apple Developer Program + macOS/Xcode are required for store publishing.

## Mobile Responsive Fixes & Android v1.0.1 (versionCode 2)
- **Status:** Completed & verified in headless Chrome responsive matrix (`mobile/scripts/responsive-test.mjs`, 199 checks, 0 failures) and smoke test (`mobile/scripts/smoke-test.mjs`, ALL CHECKS PASSED). Signed release APK + AAB rebuilt with the same keystore; published as GitHub Release v1.0.1.
- **Responsive fixes:** On phones (`≤600px`) top-nav pills now use a 2×2 equal-height single-line grid so all 4 items (الورد القرآني / الأذكار / أخطائي / السجل) are fully visible with no edge clipping; tablets keep the horizontal row. Boot overlay scroll-locked (`html.m-booting`) with centered logo/title/progress and no scrollbar, tuned compact landscape layout. Safe-area padding respected on all views. Quran page padding/line-height tuned so Al-Fatiha + hint fit completely on 320×568. All interactive targets ≥44×44 (including inputs, Quran font buttons, settings controls). Root font scale 1.3× verified.
- **Test matrix & screenshots:** 320/360/390/412/430/768 portrait, 568×320/844×390/1024×768 landscape, font scale 1.3× (320/360/390/430/768), all 7 views + deep states (home search dropdown, reader range popover, saved-session results, adhkar reader/completion, Quran jump/search/wird sheets, reader drill) + boot overlay + update banner. Curated screenshots committed under `docs/screenshots/mobile-responsive/` with an index README.
- **Release artifacts:** `Tasmee3-Android.apk` 135,199,541 bytes (128.9 MiB), SHA-256 `0b9382063eda8fa8b66b70dc5a1923f1237219822737caa76244962007869a8f`, package `com.tasmee3.app`, versionName `1.0.1`, versionCode `2`, signed with the same release cert SHA-256 `79f58834a8eb8dca605aedfce0bbc7aaa056d2c484784a9d3d990ad13dd68ee4`. AAB also built (SHA-256 `d23d8ee184c881d8bc1e6548241f1d93c521ede5c2de021b77909b0a3c44c9e5`). Release notes: `docs/releases/android-v1.0.1.md`.
- **Update verification:** Smoke test simulates installed v1.0.0 (build 1) seeing GitHub release v1.0.1: launch banner «يوجد تحديث جديد» with versions/size/in-place note, download opens exact `Tasmee3-Android.apk` URL, dismiss hides banner, Settings manual check works, latest-release state and offline state handled. In-place update over v1.0.0 preserves data (same package + same signing key, higher versionCode).


## v1.6.0 — إصلاحات المراجعة الخارجية فقط (Golden Quran architecture)

- **النطاق:** إصلاح إصدار فقط بناءً على المراجعة الخارجية؛ بلا ميزات جديدة. التسميع السحابي غير مشحون (لا مزوّد/مفتاح موثوق)، والصوت يبقى على الجهاز.
- **التوثيق والصدق:** README محدّث للإصدار `1.6.0` وحجم APK الفعلي `36.5 MiB`؛ حُذف/وُسم ادعاء المحاكاة «0.00 خطأ وهمي»؛ `REVIEW.md` أُعيدت كتابته لمعمارية Golden مع جدول فحص كامل PASS/FAIL/إصلاح؛ `mobile/README.md` محدّث (Golden، ABIs، Node 24، v1.6.0).
- **التفسير:** واجهة المكتبة مخفية، `TAFSIR_UI_ENABLED = False`، نقطة القراءة 404 عربية واضحة، قاعدة QuranEnc مستبعدة من حزمة الويب/APK، والإسناد محفوظ مع توثيق العودة بعد الإصلاحات.
- **التذكيرات:** `setAlarmClock` عند توفر الإذن الدقيق مع بديل `setAndAllowWhileIdle`؛ شاشة «صحة التذكيرات» (إشعارات/دقة/بطارية/شركة مصنّعة) بزر إصلاح لكل صف + «جرّب التذكير بعد دقيقة» (ID 1098) + اختبار إشعار؛ إرشاد Xiaomi/Oppo/Vivo؛ توجيه النقر، التخطي عند الإنجاز، وإعادة الجدولة بعد BOOT_COMPLETED/MY_PACKAGE_REPLACED/TIME_SET/TIMEZONE_CHANGED.
- **الهواتف الرخيصة:** إضافة `armeabi-v7a` إلى `abiFilters`؛ APK النهائي يحتوي `lib/armeabi-v7a/libtasmee_golden.so` و`arm64-v8a` و`x86_64`. (لا يتوفر جهاز/محاكي لقياس زمن الإقلاع/الذاكرة؛ لم تُختلق أرقام.)
- **استجابة الواجهة:** فحص آلي `ui-sweep-test.mjs` يغطي جميع الشاشات والأوراق والتبويبات ومسارات التنقل والرجوع ويُنهي بـ ALL CHECKS PASSED؛ أُصلح إغلاق ورقة الآية بعد المشاركة وتحديث عنوان القارئ فورياً؛ إجراءات Python تُسلسل عبر طابور واجهة (`window.tasmee3UiQueue`)؛ أزرار المحرك تعرض حالة تعطيل + سبب مرئي وtoast عند النقر بدلاً من الصمت.
- **ضبط التسميع:** الوضع الهادئ `red_min_confidence = 0.75`؛ في مسار Golden أول خطأ يظهر كهرماني `uncertain` بلا تنبيه، والثاني المتتالي يحوّله أحمر مع تنبيه واحد فقط، والتصحيح الذاتي قبل التأكيد يمسح الانتظار؛ تصدير تقارير «دي مش غلطة» JSON من الإعدادات (مغطى في UI sweep).
- **الخصوصية:** لوحة «امسح كل بياناتي» تعرض الحجم والعدادات وتطلب تأكيداً صريحاً ثم تحذف الجلسات والأخطاء والتقارير والتسجيلات وتقدم الأذكار/الورد والمحفوظات والملاحظات وتُفرّغ SQLite، مع حفظ الإعدادات؛ `save_recordings` متوقف افتراضياً.
- **الاختبارات:** `pytest -q` → 138 اختباراً ناجحاً (منها اختبارات Golden للمقطع الثاني/التصحيح الذاتي، اختبار API للمسح الكامل، اختبارات إخفاء التفسير والتذكيرات)؛ `node --check` نظيف؛ `ui-sweep-test.mjs` و`responsive-test.mjs` و`smoke-test.mjs` خضراء.
- **البناء والنشر:** بناء موقّع بنفس المتجر (cert SHA-256 `79f58834a8eb8dca605aedfce0bbc7aaa056d2c484784a9d3d990ad13dd68ee4`):
  - `mobile/builds/Tasmee3-Android.apk` — 38,247,895 بايت (36.5 MiB)، versionName `1.6.0`، versionCode `17`، SHA-256 `6bcf2a1ef22e44dd7224c801e15c0f366b87d27764372595040b55a41634fed3`.
  - `mobile/builds/Tasmee3-Android.aab` مبني ومرفوع مع الإصدار.
  - GitHub Release `v1.6.0` مع ملاحظات `docs/releases/android-v1.6.0.md`؛ أصل ويندوز `Tasmee3-Windows-x64.zip` يُبنى عبر `windows.yml` على الوسم.
- **الحدود الصريحة:** لا جهاز/محاكي أندرويد لإثبات إطلاق الإشعارات/الإقلاع البارد/الذاكرة فعلياً؛ التحقق عبر البناء الموقّع، تفتيش Manifest/ABIs، واختبارات آلية.
