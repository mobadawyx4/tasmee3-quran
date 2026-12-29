# Engineering Decisions — Tasmee3 (سمّع)

This document records the architectural, stack, model, data, and design decisions made autonomously during development.

## 1. Application Stack: Python 3.12 + FastAPI + Local Arabic RTL Web UI

**Decision:** Use a Python FastAPI backend (`uvicorn`) serving a local single-page Arabic RTL web interface (vanilla HTML/CSS/JavaScript, zero external CDN dependencies) instead of PySide6.

**Why:**
- **Size discipline:** The project targets an installed size of ~100–150 MB including the ~82 MB ASR model. PySide6 alone installs ~180–250 MB of Qt binaries, which would exceed the budget before adding the speech model. FastAPI + Uvicorn + `pywhispercpp` + vanilla HTML/CSS/JS keeps the entire install well within budget.
- **Cross-platform microphone access (Linux Mint & Windows):** Serving on `http://127.0.0.1` is treated as a browser Secure Context, enabling Web Audio API / `MediaRecorder` microphone capture on both Linux Mint (PulseAudio/PipeWire) and Windows (WASAPI) without native `PortAudio`/`PyAudio` compilation issues. The frontend encodes 16 kHz mono PCM WAV directly in the browser via Web Audio API so live recording works even without `ffmpeg`, while `ffmpeg` is used when available to decode uploaded audio formats (MP3, WebM, OGG, M4A).
- **Arabic RTL UI & Dark Mode:** Native HTML/CSS `dir="rtl"` rendering provides crisp Arabic typography, reliable blur/reveal transitions for hidden-text memorization mode, and clean dark-mode styling with zero build toolchain required at runtime.

## 2. Speech Recognition Model: `tarteel-ai/whisper-base-ar-quran` (GGML `q8_0`) via `pywhispercpp`

**Decision:** Use the GGML `q8_0` quantized conversion (~82 MB) of `tarteel-ai/whisper-base-ar-quran` (Apache-2.0) running locally via `pywhispercpp` (`whisper.cpp` Python bindings).

**Why:**
- **Lightweight offline footprint:** ~82 MB model + small `pywhispercpp` wheel vs. >1.5 GB for PyTorch + Hugging Face `transformers`.
- **Fast CPU inference:** Runs comfortably on standard laptop CPUs (tested on Intel Core i7-1065G7) without requiring a discrete GPU.
- **Per-word confidence:** `whisper.cpp` exposes token-level probabilities via `_pywhispercpp` (`whisper_full_get_token_data`), allowing per-word confidence estimation so low-confidence words are marked yellow ("uncertain — listen again") rather than false-positive red mistakes.
- **Strict blind transcription:** The model is never given the expected ayah text as an `initial_prompt`. It transcribes purely from audio with `language="ar"` so mistakes are never masked by prompt bias.
- **First-run download + SHA-256 verification:** The model is NOT committed to the repository. On first run, the app downloads the public `.bin` file from Hugging Face (no token required), verifies its SHA-256 checksum, caches it locally, and operates 100% offline thereafter.

*(Gate 1 empirically verified: `pywhispercpp 1.5.3` loads the SHA-256-verified `q8_0` model cleanly on CPU. Importantly, `tarteel-ai/whisper-base-ar-quran` was fine-tuned on single-ayah clips without timestamp tokens, so passing raw >20s multi-ayah recordings with default timestamps caused Whisper to skip leading/mid segments. Adding `no_timestamps=True` and pure-NumPy energy-based pause chunking (~3–12s chunks cut on natural >=250ms silent pauses) fixed this completely, achieving 38/38 words (100%) blind accuracy with full tashkeel across all three Gate 1 samples.)*

## 3. Quranic Text Data: Tanzil Uthmani Text (CC BY 3.0)

**Decision:** Bundle the official Tanzil Project Uthmani Quran text (`quran-uthmani.xml`) and structural metadata (`quran-data.xml`) verbatim from `tanzil.net`.

**Why:**
- Widely verified, standard Uthmani text with full diacritics/tashkeel and waqf marks.
- Open Creative Commons Attribution 3.0 license (requires verbatim distribution and attribution to Tanzil Project with a link to `tanzil.net`, recorded in `tasmee3/data/ATTRIBUTION.md` and `README.md`).
- Small footprint (~1.5 MB total), keeping the repository well under 10 MB.
- Enforced startup & test integrity check: must contain exactly **114 surahs** and **6,236 ayat**, failing loudly otherwise.

## 4. Two-Layer Comparison Engine & Scoring

**Decision:** Separate comparison strictly into two deterministic layers plus confidence honesty:
1. **Layer 1 (Words):** Strip diacritics and Quranic annotation/waqf marks, unify Arabic letter variants (`أ/إ/آ/ٱ -> ا`, `ى -> ي`, `ة -> ه`, `ؤ -> و`, `ئ -> ي`), systematically normalize Uthmani vs. Imla'i spellings (including dagger alef `ٰ`, `وٰ -> ا` as in `الصلوة/الصلاة`, and Uthmani split/merged words such as `يَـٰٓأَيُّهَا` vs `يا أيها`), then run global dynamic-programming sequence alignment (Needleman-Wunsch / Levenshtein with similarity-aware substitution costs) to classify words as `correct`, `missing`, `extra`, or `substituted`.
2. **Layer 2 (Diacritics / Tashkeel):** Run ONLY on words matched in Layer 1. Compare base-letter diacritic sequences letter-by-letter. Always report differences as **possible** (yellow), never as certain errors.
   - **Normal mode (default):** Tolerates expected Arabic waqf/pause reductions at the end of ayat/words (e.g., final short vowel pronounced as sukun when stopping).
   - **Strict mode:** Flags all internal and word-final diacritic differences as possible yellow notes.
3. **Confidence Honesty:** Words whose ASR token probability falls below the configured uncertainty threshold (default `0.55`) are labeled `uncertain` (yellow: "غير متأكد — استمع مجدداً") rather than red mistakes when they disagree with the reference.
4. **Basmala & Isti'adha Handling:**
   - Surah 1 (Al-Fatiha): Basmala is Ayah 1 and is always expected.
   - Surah 9 (At-Tawbah): No Basmala.
   - Surahs 2–114 (except 9): When starting from Ayah 1, leading Isti'adha (`أعوذ بالله من الشيطان الرجيم`) and optional leading Basmala (`بسم الله الرحمن الرحيم`) are detected and gracefully excluded from error scoring so reciters are not penalized for reciting or omitting them.

## 5. Privacy & Local Storage

- Recordings are converted/processed in temporary files deleted immediately inside a `finally:` block after transcription completes. Audio is never saved unless the user explicitly enables saving (off by default).
- Session history (timestamp, surah/ayah range, score, summary counts, word-level comparison result — no audio) is stored locally in an SQLite database inside the user's local data directory (`~/.local/share/tasmee3/history.db`, overrideable via `TASMEE3_DATA_DIR`).
- Zero telemetry, zero analytics, zero third-party network calls after the one-time model download.

## 6. No Tajweed Claims

Tasmee3 checks **word recall and possible diacritic (tashkeel) differences only**. It does **not** evaluate tajweed rules (madd length, ghunna, ikhfa, idgham, qalqalah, makharij, etc.) and does not replace a qualified Quran teacher. This is stated plainly in the UI and README.

## 7. Offline Quranic Typography, Dual Theme, and On-Demand Reference Audio

- **Bundled Quran Font:** Bundled `AmiriQuran-Regular.ttf` (134 KB, SIL Open Font License 1.1) locally under `tasmee3/static/fonts/` via `@font-face` so Uthmani Quranic script renders cleanly offline without external font requests or CDNs.
- **Light & Dark Modes:** Both themes are implemented using CSS custom properties (`[data-theme="dark"]` and `[data-theme="light"]`), responsive for mobile and desktop screens, with theme preference persisted in `localStorage`.
- **On-Demand Reference Playback («اسمع الآية صح»):** No recitation audio is bundled in the repository. Clicking «اسمع الآية صح» requests `GET /api/listen?surah=S&ayah=A`, which fetches only the requested single ayah MP3 on demand from EveryAyah (Sheikh Mahmoud Khalil Al-Husary) and caches it locally under `~/.cache/tasmee3/recitations/`, failing gracefully with an Arabic offline message if no internet is available.

## 8. Live Recitation Mode («الوضع المباشر»)

- **Architecture:** Browser Web Audio API records continuously without blocking, slicing 16 kHz mono WAV chunks on natural pauses (`>= 2.8s` with `>= 350ms` silence, hard ceiling `4.8s`) and pushing them into an asynchronous FIFO upload queue (`POST /api/live/{id}/chunk`). FastAPI decodes and runs strictly blind `whisper.cpp` transcription on a worker thread (`anyio.to_thread.run_sync`) so recording and UI remain responsive.
- **Progressive Pointer Alignment (`tasmee3/engine/live.py`):**
  - Maintains a `pointer` into the expected reference words. Unreached words remain hidden (`expected: null`) even on the wire, preserving hidden-text memorization mode.
  - Confirmed matches reveal in green one by one (Layer 2 diacritic warnings reveal in yellow, silent).
  - Low-confidence words show yellow (`غير متأكد`) with **no sound and no red underline**.
  - Substituted/extra words underline the current expected word in red, trigger a single local WebAudio alert chime (`alert_played` flag guarantees at most one beep per wrong word), and hold the pointer until corrected or skipped via **«تخطي»** (`POST /api/live/{id}/skip`).
  - Skipped/missing words detected via lookahead (up to 4 words, confirmed by 2 consecutive matches for multi-word jumps) are underlined red with a single alert.
  - Finalizing (`POST /api/live/{id}/finish`) constructs the standard `ComparisonReport` directly from the live session's finalized word slots so the final report always matches live results 1-to-1.
- **Local WebAudio Alert Sound:** Synthesized locally via `AudioContext` (`480 -> 360 Hz` sine glide, 170ms, safe peak gain `0.16`, zero external audio files) with a `live_alert_sound` toggle in local SQLite settings.
- **Measured Latency & Honest Limitations:**
  - Measured on CPU (Intel Core i7-1065G7, offline `whisper.cpp q8_0`) across 8 real audio chunks (2.5–14.9s each): **min 1,310 ms, mean 1,491 ms, max 1,804 ms** (RTF `0.12x–0.54x`, well faster than real time so chunks do not backlog).
  - *Limitations:* (1) Feedback arrives per pause-cut chunk (~3–5s speech + ~1.5s inference) rather than sub-second frame streaming. (2) Continuous recitation without any 350ms pause hits the 4.8s hard cut, which may occasionally split a word across chunk boundaries. (3) Automatic skip lookahead covers up to 4 words to avoid false jumps on repeated Quranic words; longer skips hold the pointer until corrected or skipped with «تخطي».

## 9. Five Recitation-Aid Features & Printed Mushaf Page UI Redesign

- **Tap a Mistake to Hear It Right:** Clicking any red, yellow, or gold word in either live mode or the final report opens an inline detail panel comparing expected vs. heard words and streams/caches only the relevant single-ayah audio on demand via `GET /api/listen?surah=S&ayah=A` (zero audio bundled in repo).
- **Hint Button («لمّح لي» / «تلميح»):** `POST /api/live/{id}/hint` reveals only the single next expected word in warm gold (`color="gold"`, `status="hinted"`) without an alert beep and hands control back to the reciter. Once recited, the word stays marked `hinted` (never promoted to correct-from-memory) with a transparent `0.35`-word score deduction.
- **Mistakes Log & Drill Mode («أخطائي» & «تدرّب على أخطائي»):** Recurring `missing`, `substituted`, and `hinted` mistakes (never low-confidence yellow guesses) are accumulated locally in a SQLite `mistakes` table (`UNIQUE(surah, ayah, word_index_in_ayah)`), grouped by surah/ayah via `GET /api/mistakes`. Drill mode (`GET /api/mistakes/drill`) starts 3 words before each mistake (`start_word_offset`) with text hidden.
- **Three Correction Strictness Levels (`light` / `normal` / `strict`):**
  - `خفيف` (`light`): Layer 1 word errors only (no diacritics); live mode continues without hard-stopping.
  - `عادي` (`normal`): adds Layer 2 pause-tolerant yellow diacritic flags; live mode allows self-correction or smooth continuation.
  - `صارم` (`strict`): adds Layer 2 strict yellow diacritic flags and strictly locks the live pointer on any wrong word until corrected or skipped via «تخطي».
  - None of the three levels makes any tajweed claim.
- **Similar-Verse Slip Detection (`tasmee3/engine/similar_verse.py`):** Offline inverted n-gram index over all 6,236 Tanzil ayat (cached once in memory). Triggers only under strict high-confidence thresholds (`F1 >= 0.70`, decisive margin `>= +0.15` and `>= +2` words over expected, plus `>= 2` shared mutashabih vocabulary words) and displays a side-by-side comparison highlighting differing words. Returns `None` whenever unsure.
- **Printed Mushaf Page UI Redesign:** Original CSS + inline SVG geometric corner ornaments, thin double border, ornamental Surah header band, inline 8-point rosette ayah-end medallions with Arabic-Indic numerals, warm cream paper light mode and deep green-charcoal dark mode, zero-jump in-place empty line placeholders (`color: transparent` preserving exact word widths and ayah medallions), soft mint-green current / soft amber next / red underline / yellow / gold live highlights, live bottom status bar (`قلت: ... • التالية: ...`, sound/strict toggles, stop & close), and mobile-first 5-button bottom action dock (`تلميح`, `اختبار`, `سمّع/حفظ`, `إخفاء الآيات`, `تحديد الآيات`).

## 10. Real-Microphone Accuracy Fixes & Modern Continuous Mushaf UI Redesign

### A. Root-Cause Findings & Architectural Fixes (Al-Baqarah 2:1–5 Real-Mic Session #3)
Inspecting the saved live session #3 (`S2:1–5`, 10 chunks, `43.52s`, score `83.3`, `30 correct, 3 missing, 3 substituted, 1 diacritic`) exposed 4 concrete causes:
1. **Non-overlapping 4.8s live chunks cut words mid-phrase:** The hard cut split `رَزَقْنَاهُمْ يُنْفِقُونَ` into `رَزَقْنَا` (losing `هُمْ يُنْفِقُونَ`) and split `بِمَا أُنْزِلَ` into `بِمَاءٍ | مَا أُنْزِلَ`.
2. **Greedy live pointer lock dropped valid following words:** When `الصَّلَاوَاتِ` mismatched `ٱلصَّلَوٰةَ`, the old greedy aligner held the pointer and discarded the cleanly recited `وَمِمَّا` because the next word (`رَزَقْنَا`) was truncated, later jumping 4 words ahead and marking `وَمِمَّا رَزَقْنَٰهُمْ يُنفِقُونَ` missing.
3. **No full-recording verification on finish:** Live audio chunks were discarded immediately without re-verifying suspicious missing/substituted phrases against the unbroken full recording.
4. **Layer 2 `ـٔ` (`HAMZA_ABOVE`) cluster bug:** In `tasmee3/engine/normalize.py`, `extract_letter_clusters` walked past `U+0654` after stripping tatweel, overwriting `ل`'s sukun with `ٔ`'s fatha on words like `وَبِٱلْـَٔاخِرَةِ` and `وَلَلْـَٔاخِرَةُ`.

**Fixes implemented:**
- **Overlapping live chunks + deduplication:** Browser prepends `0.85s` of the previous chunk's tail (`state.liveOverlapTail`) and sends `overlap_seconds` to `POST /api/live/{id}/chunk`. Backend deduplicates 1–4 overlapping boundary words and heals immediate self-corrections (`_deduplicate_overlap_and_self_correct`) unpenalized.
- **Flowing non-blocking DP alignment (`light` / `normal` modes):** `_process_flowing_dp_chunk` runs globally optimal DP over the lookahead window, underlining mistakes red with a single alert and **continuing forward** so correct words keep revealing green without blocking the reciter. `strict` mode retains pointer-locking (`_process_strict_chunk`).
- **RAM-only full-recording reconciliation:** Non-overlapping live samples are buffered strictly in RAM (`full_audio_parts`) during the live session and immediately cleared inside `finally:` on finish/cancel (never written to disk). When `has_suspicious_errors_for_reconciliation()` triggers on `POST /api/live/{id}/finish`, a single unbroken blind pass (`reconcile_with_full_transcription`) heals any phrase/word dropped by a chunk cut while preserving `hinted` markers.
- **Fixed `extract_letter_clusters`:** Stopped diacritic scanning at `HAMZA_ABOVE` (`U+0654`), fixing all 773 Uthmani `ـٔ` occurrences in Layer 2 and dropping Track A Layer 2 diacritic false alarms by 60% (`1.61 -> 0.64 per 100 words`).

### B. Modern Continuous Mushaf UI Redesign
- **Zero word chips/boxes:** Both Live/Mushaf and Results screens render continuous justified Mushaf text with inline ayah medallions glued via `\u00A0` (preventing orphan medallion line wraps). Word states use text color and underlines only (`correct`, red underline `missing`/`substituted`, red strikethrough `extra`, dashed amber `uncertain`/`diacritic`, gold `hinted`).
- **Focused Results View:** Displaying results hides the duplicate Mushaf card above, showing a clean header, big score, thin `6px` progress bar, one segmented 6-counter strip (dimmed zero counters), continuous Mushaf text, a simple mistake-notes list, one filled primary `سمّع تاني` button, and one ghost `اسمع الآية صح` button.
- **Modern craft & typography:** `Noto Sans Arabic` for UI text, bundled offline `Amiri Quran` strictly for Quranic text, single deep-green accent (`accent-color`) with gold used sparingly, monochrome thin-stroke inline SVG icons replacing emojis, and sleek baseline-hugging live highlights with zero tall background boxes.

## 11. Quran.com-Style Minimal Mushaf Reader, Clean Home Screen & Brand Identity (Logo)

- **Clean Minimal Reader Layout:** Re-architected the reading/recitation surface into a serene single centered column (`max-width: 720px`) resting directly on warm cream paper (`#f7f3ea` light mode; `#111815` deep warm charcoal-green dark mode) with large `Amiri Quran` text (`2.25rem`, `line-height: 2.55`), justified lines, inline SVG ayah medallions glued via `.ayah-end-pair { white-space: nowrap; }`, and zero boxes/cards around words. Authentic Madinah Mushaf Juz and Page numbers (`1..30` and `1..604`) are parsed directly from bundled `tasmee3/data/quran-data.xml` via binary search and shown quietly in the minimal sticky topbar alongside the Surah/Ayah dropdown and 3 clean icon buttons (Hide/Show, Theme, Settings).
- **Clean Home Screen:** Dedicated Home view featuring the brand lockup, a single live search/pick bar for all 114 surahs + quick shortcuts, a "Continue where you left off" card, and a conditional "Today's review" card when mistakes exist — zero clutter.
- **Logo Design & Selection:** Explored 3 hand-built geometric SVG concepts in `docs/logo-concepts/` (A: Open Mushaf + Golden Arcs, B: Calligraphic `س` Wave + Bowl, C: Rub el Hizb Medallion + 3-Bar Recitation Wave), rendered and inspected all three at `160px`, `64px`, `32px`, and `16px` on light & dark backgrounds (`docs/logo-concepts/concepts-comparison.png`).
  - **Chosen Concept: Concept C (Rub el Hizb + Recitation Wave).** Why: (1) unmistakable Quranic identity echoing the Mushaf's own ayah medallions; (2) immediately reads as voice/recitation via the bold 3-bar symmetric waveform with golden center bar; (3) zero Wi-Fi confusion (unlike Concept A at 16px) and zero letter-dot ambiguity (unlike Concept B's diamond above `س`); (4) zero fragile gradients and razor-sharp legibility down to `16×16px` favicon size in both light and dark themes.
  - All brand deliverables (`icon.svg`, `icon-dark.svg`, `logo.svg`, `logo-dark.svg`, `favicon.ico`, `favicon-16/32/192/512.png`, `app-icon.png`, `docs/brand/readme-header.png`, `docs/brand/og-preview.png` `1200×630`) are generated 100% locally via `scripts/build_brand_assets.py`.

## 12. Warm Aged-Leather Brown + Gold Identity & Light-First Default Theme

- **Color Palette Overhaul (Single CSS Token Source in `tasmee3/static/styles.css`):** Replaced deep green across every screen, SVG logo, favicon, README banner, and OG preview with an aged-leather Mushaf brown + gilded gold identity:
  - **Light Mode (Default on First Open):** Warm white-cream paper (`#fbf8f3`) with crisp white surfaces (`#ffffff`), espresso ink (`#221a14`, >15:1 contrast), aged-leather brown primary/correct-word accent (`#6b4423`, 8.0:1 against white buttons / 7.6:1 on `#fbf8f3`), and Mushaf gilt gold (`#b48428`).
  - **Dark Mode (User-Selectable & Remembered):** Deep warm brown-charcoal (`#16120f`) with walnut surfaces (`#201a16`), warm ivory ink (`#f3ede4`), saddle-brown primary buttons (`#8c5628`, 5.6:1 contrast with white text), and luminous caramel-brown (`#d9a46c`, 7.8:1 contrast on `#16120f`) for correct words, scores, and links so every element exceeds WCAG AA contrast.
  - **Functional Color Separation:** Vivid crimson red (`#c62828` light / `#f46a65` dark) underlines for wrong/missing words, bright amber (`#c98608` / `#efc04a`) dashed underlines for uncertain/diacritic notes, warm gold highlight for hints, and soft beige highlight for the current/next word — clearly distinct from warm brown in both themes.
- **First-Open Default Light Theme:** `index.html` (`data-theme="light"` + synchronous pre-paint script) and `app.js` (`initTheme()`) default to Light Mode for first-time users while remembering Dark Mode in `localStorage` once toggled. Verified with a brand-new empty Firefox profile (`docs/screenshots/fresh-default-home.png`, byte-identical to `home-light.png`).

## 13. Offline Adhkar («الأذكار») & Daily Wird Integration
- **Authentic Open-Source Dataset (`tasmee3/data/hisn-al-muslim.json`, 189 KB):** Selected [`asellam/HisnElMuslim`](https://github.com/asellam/HisnElMuslim) (`commit 872764ca013116c905f7fc9c3dc972c27cd37d4a`, explicit **MIT License**) because it provides the full printed edition of *حصن المسلم* (133 chapters, 302 entries) with Arabic diacritics, verified positive integer repeat counts, and hadith/virtue references, programmatically cross-checked by its author. Bundled verbatim with zero invented or altered text; `tasmee3/adhkar.py` validates all 12 curated categories (`morning`, `evening`, `sleep`, `waking`, `after_prayer`, `mosque_home_restroom`, `travel`, `food`, `wudu`, `distress`, `ruqyah`, `misc` — 154 adhkar) strictly at startup.
- **Calm Counting & Vibration-Free Completion:** Single-card reading view in the brown/gold/cream palette with a `132px` SVG circular progress ring counting down in Arabic-Indic digits (`٣٣ → ٠`), touch swipe + keyboard (`ArrowLeft`/`ArrowRight`/`Space`) navigation, soft visual completion transitions with zero `navigator.vibrate` calls, and completion state (`«أكملت أذكار الصباح ✓»`).
- **Daily Local Persistence & Fair Streak Rule:** Saved in local SQLite (`adhkar_daily_progress` table keyed by user's local `YYYY-MM-DD` date + `category_id`) so closing and reopening resumes right at `current_index` with exact remaining counts. Consecutive-day streak counts days where **both** `morning` and `evening` are completed; during an in-progress day (before midnight), an active streak ending yesterday remains visible until today completes or the day passes.
- **Local Browser Notification Reminders (OFF by default):** Configurable morning/evening `HH:MM` times stored locally in SQLite settings (`adhkar_reminders_enabled: false` by default). Uses only the browser's `Notification` API while the local app tab is open, requests permission only when explicitly enabled, deduplicates per day/slot in `localStorage`, and requires zero servers or network calls.

## 14. Quran Daily Wird, 604-Page Mushaf View & Khatmah Tracking
- **Page metadata source:** Reused the existing bundled Tanzil `quran-data.xml` Juz/Page metadata rather than adding another dataset or external API. Parsed the metadata's page/juz suffix ranges into explicit per-page start/end pairs and validated all 604 pages × 30 juz are contiguous and cover all 6,236 ayat exactly once at test time. A page can straddle a juz boundary (pages 62, 121, 201, 502), so page payloads expose both `juz` and `juz_end`, and the UI shows a dual-juz chip when they differ.
- **Storage model (local SQLite, no accounts):**
  - `quran_daily_progress(day_date PK, pages_json, completed, manual_complete, completed_at, updated_at)`: counts unique pages read per local day; reaching the active daily target auto-completes the day, and «أكملت ورد اليوم» sets an explicit manual-complete flag (persisting even if below goal).
  - `quran_bookmark(id=1, page, surah, ayah, updated_at)`: exact stopping place. Defaults to Al-Fatiha 1:1 when absent (reported with `has_bookmark=false`), restored on reopen, saved immediately when tapping any ayah, and advanced to the next page's first ayah when marking a page read (kept at 114:6 on the final page).
  - `quran_khatmah(...)`: lazily creates the first active khatmah on first status read; accumulates unique pages only while the khatmah is active; completes at 604/604; `completed_count` is `COUNT(*) WHERE completed=1`. Starting a new khatmah via `POST /api/quran/khatmah/new` is rejected with `409` unless the current one is complete, then resets the bookmark to page 1 and records a new active row (the 30/60/90-day setting feeds future khatmahs). Only fully completed 604-page khatmahs increment the completed counter.
- **Goal math & estimated finish date:** In `pages` mode the daily target is `quran_daily_goal_pages` (default 5). In `khatmah` mode it is `ceil(604 / quran_khatmah_days)` (`30→21`, `60→11`, `90→7`). Khatmah percentage is unique pages read / 604; remaining is `604 - read`. Estimated finish uses the **observed pace** (`pages_read / elapsed_days` in the active khatmah, day 1 counted) and only falls back to the target pace before any page is read; finish date = today + `ceil(remaining / pace)`. When complete it reports the completion date — avoiding optimistic promises that ignore actual pace.
- **Streak rule:** Mirrors the adhkar streak: consecutive completed Quran-wird days; if today is still in progress, yesterday's active streak remains visible until today is completed or the day rolls over; best streak is stored as a derived value from completed days.
- **Frontend & offline reminders:** Quran view is a full-height (`100dvh`) mushaf layout in the existing brown/white tokens with a `1080px` max-width stage, slim topbar, full-height page frame, and viewport-anchored bottom bar. `Amiri Quran` defaults to `1.65rem` with `2.3` line-height on desktop and a `0.78` scale factor with `2.15` line-height on phones so a typical Madinah page fills the readable frame; localStorage font-size (`tasmee3_quran_font_size`, 1.45–3.2rem, 0.15 steps) still overrides the user preference. Navigation is RTL-aware (left edge/swipe-left/ArrowLeft/PageDown = next page; right edge/swipe-right/ArrowRight/PageUp = previous), uses a per-session page cache plus adjacent prefetch with request sequencing (so rapid turns never get dropped by a loading lock), and plays a short direction-aware slide/fade. Page navigation saves the page start as the bookmark unless opened via restore/boot, and bookmark writes are serialized through a promise queue so tapping an ayah right after turning a page cannot be overwritten by the in-flight page bookmark. The optional reminder (OFF by default) uses the browser `Notification` API only while the app is open, deduplicated per local day in `localStorage`, and requests permission only when the user saves settings with it enabled. Font size is per-device UI state (localStorage); goal/bookmark/khatmah data are in SQLite and work offline with no account.
- **Repo size discipline:** The 6 refreshed/new screenshots were quantized to 128-color palette PNGs (~40–53 KB each instead of 140–500 KB RGBA) so the tracked repository stays around ~6.2 MB (under the ~6.5 MB budget) while keeping text legible in light and dark modes.

## 15. Performance, Packaging & Native Desktop Launcher
- **Lazy + cached backend, warm model, immutable assets:** `SimilarVerseIndex` is built lazily; `word_error_count < 2 or report_score >= 88.0` short-circuits before slip detection; `QuranTranscriber.warm_up()` runs in a daemon thread at startup; live chunks accept in-memory PCM16 WAV to avoid tempfile overhead; static assets use long-lived immutable caching when versioned (`?v=`), gzip for compressible responses, and `no-store` for root HTML. `WHISPER_AUDIO_CTX` fixed at 1024 after validation (0/12 word mismatches vs 3 at 768); ASR prompting remains strictly blind.
- **Bundled data inside the package:** `data/` moved to `tasmee3/data/` so wheels/pip/pipx/PyInstaller all ship the Quran text, metadata, and adhkar corpus without relying on repository-root files.
- **Desktop launcher (`packaging/linux/tasmee3-desktop`):** Singleton-per-port via health check + PID file + `flock`; starts `python -m tasmee3 --no-browser` detached with logs under `~/.local/share/tasmee3`; opens Chrome/Chromium in `--app` mode with a dedicated profile (`translate.enabled=false`, `accept_languages=ar`) or falls back to `xdg-open`; focuses an existing `Tasmee3` window instead of duplicating; closing the window leaves server/data untouched; `--stop` terminates only the Tasmee3 server and its dedicated profile windows. Desktop entry uses `Icon=tasmee3`, `Categories=Education;`, `StartupWMClass=Tasmee3`, and a `Stop` action.
- **Windows packaging:** PyInstaller spec bundles static/data plus `pywhispercpp`/`uvicorn` via `collect_all`; CI runs standalone + installer smoke tests. The standalone exe still uses the browser UI (no WebView2 dependency) and supports `--download-model` / in-app first-run prompt.
