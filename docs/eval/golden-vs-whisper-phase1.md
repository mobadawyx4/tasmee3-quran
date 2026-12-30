# Phase 1 evaluation — Golden Quran Tasmee Engine vs current Whisper engine

**Date:** 2026-12-30
**Branch:** `eval/golden-tasmee` (created from shipped `main` commit `e8dd338`, v1.0.1; shipped app **not modified**)
**Golden:** [Golden-Quran/tasmee-engine](https://github.com/Golden-Quran/tasmee-engine) v0.8.1, commit `893b2f7b7064dda9589653cbb3ae188a8e8b6853` (2026-12-27), Python extension + C engine built locally
**Whisper:** current shipped engine — `tarteel-ai/whisper-base-ar-quran` GGML `q8_0` (81,768,585 B), whisper.cpp via `pywhispercpp`, blind, no prompt
**Harness:** `scripts/eval_golden.py` → `docs/eval/golden-head-to-head-phase1.json`, log `docs/eval/golden-head-to-head-phase1.log`

## Decision summary

**Verdict: mixed — Golden does NOT win cleanly on every accuracy axis. I have NOT started Phase 2 and am waiting for explicit approval.**

- **Golden clearly wins on:** false alarms on correct recitation (Track A 0.96 vs 2.25 red/100 words; Track D 0.50 vs 7.96 red/100 words), robustness (continuous recitation, 1.35× fast pace, a 1.2 s mid-ayah pause, white/pink noise), speed (~4.1–4.2× faster end-to-end, ~22× less CPU, 2.7 ms mean per 100 ms streaming chunk), RAM (92 vs 263 MB), model size (24.6 vs 81.8 MB) and APK footprint (≈37–42 MB vs 135.2 MB if the Whisper plugin/model is replaced, possibly ≈25 MB if Pyodide is also removed later), and it gives explicit harakat reasons (`vowel` / `madd` / `ghunnah` / `qalqalah`) for yellow findings.
- **Golden loses / regresses on deliberate mistakes and app behaviour:**
  - Track B1 spliced real-audio mistakes: **5/8 vs Whisper 7/8**. It has **no extra-word/extra-ayah verdict at all** (0/2 extra cases; repeated ayah is silently accepted), and on 2 of the 6 missing/substituted cases the session **stalls incomplete** with `current`/`pending` words instead of flagging and continuing.
  - Scripted mistakes: it **forgives `الضَّالِّين` recited as `الظَّالِّين` (ض→ظ)** as fully correct, while Whisper flags it `substituted`. Golden's `near_twin` table intentionally forgives several letter pairs (ض↔ظ, ض↔د, ص↔س, ط↔ت, …). In a systematic single-letter swap probe on Al-Fatiha 1:7, 157/891 swaps (17.6%) were forgiven.
  - Similar-verse slip (expected Al-Falaq 113:1-3, audio is An-Nas 114:1-3): Golden returns **0 wrong**, 3 correct + 1 current + 9 pending, incomplete, with no slip notice. Whisper flags 5 missing + 5 substituted and the existing `SimilarVerseIndex` detects An-Nas 114. (Golden does have a phoneme transcript + a whole-mushaf locator in C/Kotlin/web, so an app-layer slip notice is technically feasible — but it is not in the Python `Checker` API and would need Phase 2 work.)
  - Session recovery: missing/substituted ayat can leave Golden's session incomplete; the current app's live pointer semantics (missing/extra categories, continuation after skip, skip button, self-correction healing) would need an app-side adapter and recovery logic.
- **Licence: compliant and bundleable.** Code is Unlicense; model is CC BY-SA 4.0; the unchanged model can ship in the MIT app as a collection with attribution, licence text and Golden's training-data `NOTICE` (prepared in `docs/eval/golden-attribution/`). No legal blocker.

Because deliberate-mistake detection, extra/missing behaviour and slip handling are core features of the product and are currently **worse** with Golden, the overall result is mixed rather than a clear win. Phase 2 is a large rewrite of the live layer on desktop + Android; it should only proceed with your approval and an agreed plan for the gaps above.

---

## 1. Method

All engines received the **same WAV files** (16 kHz mono 16-bit PCM).

| Track | Inputs | Golden | Whisper |
|---|---|---|---|
| **A — clean professional passages** | 12 EveryAyah passages (Husary/Alafasy, 311 words, 504.5 s audio), identical to existing `scripts/evaluate.py` Track A | `tasmee.check()` on WAV | `QuranTranscriber.transcribe_file()` + `compare_recitation()` |
| **B1 — spliced real-audio mistakes** | Existing 8 `mistake_0..7.wav` files (missing 4, extra repeated 2, substituted 2) | `tasmee.check()` on WAV; detection = a `wrong` word in the target ayah | existing `compare_recitation()`; detection = expected error category ≥ existing minimum |
| **B2 — scripted mistakes** | skipped word, substituted word, wrong vowel, الضالين short madd, الضالين ض→ظ, repetition, self-correction, similar-verse slip | `Checker.hear()` on Golden phoneme script | `compare_recitation()` / `LiveRecitationSession.process_chunk_words()` on identical Arabic word text (slip uses the WAV) |
| **D — robustness variants** | 9 deterministic WAVs: continuous multi-ayah with no pauses (Fatiha 1:1-7 Husary, An-Nas 114:1-6 Alafasy), fast pace 1.35× (same two passages, ffmpeg `atempo`), mid-ayah 1.2 s pause (Fatiha Husary, Kawthar Husary), background noise (white 20 dB SNR Fatiha, pink 15 dB An-Nas, white 10 dB Ikhlas), total 201 words | `tasmee.check()` on WAV | `transcribe_file()` + `compare_recitation()` |
| **Live latency** | Golden: `Checker.feed()` in 100 ms chunks with the 1 s lead silence its C API requires, 7 single ayat + continuous Fatiha 1:1-7, 1.5 s trailing silence | per-chunk compute and end-of-speech lag | existing `scripts/simulate_live_mode.py` (8 real API chunks over Fatiha) |
| **Resources** | Separate `/usr/bin/time -v` subprocesses running the 12 Track A WAVs; same model loaded once per process | peak RSS, user/sys CPU, wall time | same |
| **Size** | Built APK zip entry breakdown; Golden model/data/native `.so` sizes, zlib compressed | measured | measured |

**Adversarial-variant construction** (`build_corpus()` in `scripts/eval_golden.py`): continuous variants trim each ayah's leading/trailing silence and join with a 5 ms click guard; fast variants apply pitch-preserving `atempo=1.35`; mid-ayah pause lengthens an existing internal quiet dip to 1.2 s; noise adds deterministic white or 1/f pink noise to 20/15/10 dB SNR measured on active speech. Every variant is built once and reused by both engines.

**Limits of this evaluation (honest caveats):**
- No `/dev/kvm` / Android emulator / real Android device, and no macOS/Xcode here. All measurements are host Linux (Python 3.12) plus an arm64 build of `libtasmee.so` (166,696 B stripped); no on-phone end-to-end timing yet. Golden's upstream README cites 86 ms per 0.64 s step on a low-end MediaTek phone (~7.4× realtime), still far ahead of Whisper, but that is vendor data, not measured here.
- Corpus is professional EveryAyah recitation plus synthetic/spliced variants. There are no ordinary-phone-user recordings; "fast hadr" is a 1.35× `atempo` transform, not a human fast reciter; noise is synthetic stationary noise.
- Golden's scripted B2 tests exercise the grader at the phoneme-script layer (`Checker.hear()`), not end-to-end audio, except for B1 and the slip WAV. Whisper's B2 scripted tests use existing word-level comparison/live APIs. This mirrors how each engine is designed to be driven.
- `simulate_live_mode.py` (Whisper) sends chunks averaging 6.02 s in that script, while the real SPA cuts chunks at ~2.8–4.8 s (`app.js` `chunkSec`/`silenceSec`). Whisper's per-chunk latency is representative but actual app alert latency also includes 2.8–4.8 s of chunk accumulation + 0.35 s silence wait; Golden instead marks progressively.
- Golden's Python wrapper does not expose the whole-mushaf locator/auto-detector that exists in C/Kotlin/web; the similar-verse result reflects the Python `check()`/`Checker` API evaluated here.

---

## 2. Clean recitation accuracy (Track A)

12 passages, **311 words**, 504.5 s audio:

| Metric | Golden 0.8.1 | Whisper `base-ar-quran` q8_0 | Winner |
|---|---:|---:|---|
| Red false alarms (`wrong` / missing+extra+substituted) | **3** | **7** (4 missing, 3 substituted) | Golden |
| Red false alarms / 100 words | **0.96** | **2.25** | Golden (2.3× fewer) |
| Yellow/diacritic findings | **2** `harakat` (1 `vowel`, 1 `qalqalah`) | **2** `diacritic_possible` | tie (count); Golden gives reasons |
| Yellow / 100 words | 0.64 | 0.64 | tie |
| Total flagged words | **5** | **9** | Golden |
| Passages with any flag | 2/12 (2:255, 112:4) | 4/12 (Fatiha Alafasy, Baqarah 2:1-5, 2:255, Asr) | Golden |
| Passages with a red flag | **1/12** (only 2:255) | 3/12 | Golden |
| End-to-end wall time (12 files) | **16.53 s** (RTF 0.033) | 69.63 s (RTF 0.138) | Golden (4.2× faster) |
| Mean per passage | **1.38 s** | 5.80 s | Golden |
| Peak RSS (subprocess) | **92.0 MB** | 263.1 MB | Golden (2.9× less) |
| User CPU time | **17.87 s** | 398.67 s | Golden (22.3× less; Whisper multithreaded) |

Per-passage findings worth noting:

- **Ayat al-Kursi 2:255 (Alafasy, 50 words):** Golden is *worse here* — 3 `wrong` (`وسِنَتُ←وفِنَتُ`, `نَومُ←مَم`, `وحِفظُهُمَا←وحِفبُهُمَا`) + 1 `harakat vowel` (`وَلءَرضَ←وَلءَرضِ`); Whisper had 0 red and 2 `diacritic_possible` (including the same `الأرض` vowel!). So Golden's 3 red alarms all occurred in one long ayah.
- **Al-Fatiha 1:1-7 (Alafasy):** Golden 0 flags; Whisper 4 missing words (the four Basmala words were skipped by Whisper when merged with 1:2).
- **Al-Baqarah 2:1-5 (Husary):** Golden 0; Whisper 2 substituted (`مِن→مِنْكَ`, `قَبْلِكَ→فَقَبْلِكَ`).
- **Al-Asr 103:1-3 (Husary):** Golden 0; Whisper 1 substituted (`ٱلصَّٰلِحَٰتِ→صَالِحَاتِ`).
- **Al-Ikhlas 112:1-4 (Alafasy):** Golden 1 `harakat qalqalah` on final `يُولَد` (heard `يُولَ`); Whisper 0.
- All other 8 passages: both 0 flags.

**Takeaway:** overall Golden is cleaner on real professional recitation and much faster, but it is not uniformly better — on the single hardest 50-word ayah it generated 3 red words where Whisper had none.

---

## 3. Spliced deliberate mistakes (Track B1, real audio)

| # | Case | Expected type | Golden | Whisper |
|---:|---|---|---|---|
| 0 | Missing Ayah 3 in Al-Fatiha 1:1-4 | missing | **DETECTED** (`wrong` at ayah 3 word 0) but **4 words left `current`/`pending` — session incomplete** | DETECTED (2 missing) |
| 1 | Missing Ayah 2 in Al-Ikhlas 112:1-4 | missing | **DETECTED** (2 wrong) | DETECTED (2 missing) |
| 2 | Missing Ayah 2 in Al-Kawthar 108:1-3 | missing | **DETECTED** (3 wrong) | DETECTED (3 missing) |
| 3 | Missing Ayah 3 in Al-Kafirun 109:1-6 (similar ayat) | missing | **DETECTED** (11 wrong, includes downstream spill) | DETECTED (5 missing) |
| 4 | Extra repeated Ayah 2 in Al-Ikhlas 112:1-4 | extra | **MISSED** (all 15 correct — no extra concept) | MISSED (Whisper deduplicated the repeat; 0 extra) |
| 5 | Extra repeated Ayah 3 in Al-Fatiha 1:1-4 | extra | **MISSED** (all 13 correct) | DETECTED (2 extra) |
| 6 | Substituted Ayah 2 (Falaq 113:2 spliced into Ikhlas 112:1-4) | substituted | **DETECTED** (2 wrong) | DETECTED (2 substituted) |
| 7 | Substituted Ayah 2 (Nas 114:3 spliced into Nas 114:1-3) | substituted | **MISSED / stalled** (0 wrong; 4 `current`/`pending`; incomplete) | DETECTED (1 substituted) |
| | **Total** | | **5/8** (missing+substituted **5/6**; extra **0/2**) | **7/8** (missing+substituted **6/6**; extra **1/2**) |

Important: Golden's `Checker` does not expose "extra" or "missing" categories — everything is `wrong` or left pending. In case 0 it flags the first word of the missing ayah as `wrong` but then never resyncs to ayah 4, leaving the rest of the session incomplete. In case 7 the substituted ayah shares its last word (`نَّاس`) with the expected ayah and Golden stalls without flagging anything. An app using Golden would need explicit watchdogs/resync logic to avoid a stuck recitation.

---

## 4. Scripted mistakes and forgiveness (Track B2)

| Case | Golden result | Whisper result | Assessment |
|---|---|---|---|
| Skipped word `رَبِّ` in 1:2 | `wrong` at word 2 (detected) | `missing` at word 2 (detected) | both catch |
| Substituted word `وَانْحَرْ`→`الكوثر` in 108:2 | `wrong` at word 2 (detected) | `substituted` (detected) | both catch |
| Wrong vowel `الْحَمْدُ`→`الْحِمْدُ` | `harakat` reason `vowel` (yellow) | `diacritic_possible` (yellow) | both catch as possible; Golden gives reason |
| الضالين with madd held short | `harakat` reason `madd` (yellow) | `diacritic_possible` (yellow) | both catch as possible; Golden gives reason |
| **الضالين recited as الظالين (ض→ظ)** | **all 9 correct — MISSED** | `substituted` at الضالين — **detected** | Whisper wins |
| Immediate repetition of `وَانْحَرْ` | all correct (forgiven) | final 100% all correct, but live emitted one transient `substituted` alert when duplicate was in the same chunk; earlier split-chunk probe emitted no alert | both forgive at end; Golden cleaner transcript-level; Whisper alert depends on chunking |
| Self-correction (wrong word then corrected) | all correct | final 100%; one alert on wrong chunk then healed | both forgive finally; Whisper alerts once, then heals |
| **Similar-verse slip:** expected Al-Falaq 113:1-3, audio An-Nas 114:1-3 (`nas_1_3_for_slip.wav`) | **0 wrong; 3 correct + 1 current + 9 pending; incomplete**; no slip notice | 3 correct + 5 missing + 5 substituted (10 errors); **`similar_verse_slip` matched An-Nas 114** | Whisper wins on red errors + slip notice |

**Systematic single-letter substitution probe (Al-Fatiha 1:7, `hear()` level):** 734/891 single-consonant swaps were flagged (82.4%); **157 (17.6%) were forgiven**. Forgiven near-twin pairs included `ض→ظ`, `ض→د`, `ص→س`, `ط→ت`, `ذ→ظ`, `ذ→ز`, `ت→ث`, `ه→ح`, `غ→خ` and others. This is an explicit design choice in `c/src/tsm_align.c` (`near_twin`: "letters a phone mic and the model trade for each other without the reciter having said a different word") to reduce false alarms, but it means real makharij mistakes on those letters can be silently accepted. It is directly at odds with catching a `ض/ظ` mistake in `الضَّالِّين`, a classic recitation error.

Golden does have a compensating strength: its `harakat` findings separate vowel / madd / ghunnah / qalqalah reasons, which maps well to the app's yellow "possible vowel/tajweed issue" display and the honesty requirement; Whisper only has a generic `diacritic_possible`.

---

## 5. Robustness variants (Track D)

All 9 variants, 201 words total:

| Variant | Words | Golden red / harakat | Whisper red / diacritic / uncertain |
|---|---:|---:|---:|
| Continuous Fatiha 1:1-7 (Husary, trimmed + 5 ms joins) | 29 | 0 / 0 | 4 / 0 / 0 (missing Basmala 1:1) |
| Continuous An-Nas 114:1-6 (Alafasy) | 20 | 0 / 0 | 1 / 0 / 0 (`مَلِكِ→فَلِكِ`) |
| Fast 1.35× Fatiha 1:1-7 (Husary) | 29 | 0 / 0 | 0 / 0 / 0 |
| Fast 1.35× An-Nas 114:1-6 (Alafasy) | 20 | 0 / 0 | 0 / 0 / 0 |
| Mid-ayah 1.2 s pause Fatiha 1:1-7 (Husary) | 29 | 0 / 0 | 4 / 1 / 1 (missing Basmala, diacritic, uncertain) |
| Mid-ayah 1.2 s pause Al-Kawthar 108:1-3 (Husary) | 10 | 0 / 0 | 6 / 0 / 0 (garbled transcription) |
| White noise 20 dB SNR Fatiha 1:1-7 (Husary) | 29 | 0 / 0 | 0 / 0 / 0 |
| Pink noise 15 dB SNR An-Nas 114:1-6 (Alafasy) | 20 | 1 / 0 (`مِن←ن`) | 1 / 0 / 0 (extra `وَالْمُؤْمِنِينَ`) |
| White noise 10 dB SNR Al-Ikhlas 112:1-4 (Alafasy) | 15 | 0 / 0 | 0 / 0 / 0 |
| **Total** | **201** | **1 wrong (0.50/100), 0 harakat** | **16 red (7.96/100), 1 diacritic, 1 uncertain** |

Golden is dramatically more robust here: 1 red flag across all variants vs 16 for Whisper. Whisper's worst failures are the mid-ayah pause in Al-Kawthar (6 red, score 50) and repeated losses of the four Basmala words in Fatiha. Fast 1.35× and white noise were handled well by both.

---

## 6. Live latency

### Golden — progressive streaming (`Checker.feed` 100 ms chunks, 1 s lead silence)

- **Per-chunk compute:** mean **2.72 ms**, median 0.14 ms, p95 **17.81 ms**, max **38.12 ms** for each 100 ms chunk (590 chunks; 58.1 s audio; total compute 1.603 s; **RTF 0.0276 ≈ 36× realtime** on this desktop; previous run RTF 0.0247).
- **Progressive marks:** in Al-Fatiha 1:1 (1 s lead silence, speech spans 1.0–5.5 s), the four words became correct at about 2.1 s, 3.2 s, 4.0 s and 5.3 s wall clock — i.e., each word is graded shortly after it is spoken while the reciter continues.
- **End of utterance:** with a 1 s lead-in, all 7 single ayat completed; last word mark / `done` occurred between **−0.86 s and +0.90 s** relative to the trimmed clip end (negative values mean the model finished the last consonant before the clip's trailing madd/breath tail ended). **Continuous Al-Fatiha 1:1-7:** all 29 words correct and session `done` **0.05 s after the audio parts ended** (into the trailing silence), 0 flags.
- **Caveat found:** Golden's C API documents that callers must feed **1 second of silence first** so its voice gate can measure room noise. When the harness fed only 0.1 s of lead, Al-Fatiha 1:4 ended with the last word stuck `current` (`دِّي` instead of `دِّين`, `done=False`); 0.0, 0.05, 0.2, 0.3, 0.5, 0.75 and 1.0 s leads all completed correctly. The app integration must prepend/keep a 1 s silence lead or ensure the recognizer gate is initialized the same way.
- Streaming also requires the exact 16 kHz mono input and the 1 s lead convention; the 25 MB model loads in ~15 ms on this host (vendor phone figure ~30 ms).

### Whisper — chunked batch (existing live API simulation)

- 8 live chunks over Al-Fatiha, mean audio chunk 6.02 s: latency **934–1700 ms** in this run (mean **1264 ms**, RTF 0.09–0.45); an identical run earlier on the same host measured **807–1153 ms** (mean 920 ms). Treat as ~0.8–1.7 s per chunk depending on host load/thread scheduling.
- In the app, a mistake is only known after the chunk closes: the SPA accumulates 2.8–4.8 s (or until 0.35 s of silence) and then sends the chunk; total time from the spoken mistake to the alert is roughly **1–5 s** and there is no progressive per-word status inside a chunk. Golden marks word-by-word with ~0.1–0.9 s lag and ~2.7 ms per 100 ms chunk.
- Mobile Pyodide/native path adds bridge overhead not measured here; Phase 2 would measure on-device.

---

## 7. Footprint and estimated APK reduction

### Current shipped APK (`Tasmee3-Android.apk`, 135,199,541 B = 135.2 MB)

| Component (zip compressed sizes) | Uncompressed | Compressed | Notes |
|---|---:|---:|---|
| Whisper model `ggml-whisper-base-ar-quran-q8_0.bin` | 81.77 MB | **74.76 MB** | asset in APK |
| `libcapacitor_whisper.so` (arm64-v8a + x86_64) | 25.49 MB | **25.49 MB** | 12.74 + 12.76 MB |
| `libc++_shared.so` (arm64-v8a + x86_64) | 18.58 MB | **18.58 MB** | required by `libcapacitor_whisper.so`; no other APK `.so` needs it (verified with `readelf -d`) |
| Pyodide runtime/wheels | 19.91 MB | **13.01 MB** | still needed by existing Python/FastAPI API unless ported |
| DEX, manifest, other web assets | 5.09 MB | **3.23 MB** | app shell, brand, static SPA |
| **Total** | | **135.2 MB** | |

### Golden components

| File | Raw | zlib -9 | Notes |
|---|---:|---:|---|
| `model.tsm` | 24,594,952 B (24.59 MB) | 20,093,014 B (20.09 MB) | SHA-256 `5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c`; same weights as ONNX |
| `word_spans.json` | 1,754,195 B (1.75 MB) | 374,613 B (0.37 MB) | 6,236 ayat phonemes + word boundaries |
| `tokens.txt` | 284 B | <1 KB | 47 phoneme tokens |
| `libtasmee.so` arm64 stripped | 166,696 B (0.17 MB) | 101,132 B (0.10 MB) | built here with NDK 30 + CMake 3.22.1; per ABI; web WASM is 0.11 MB SIMD (+0.10 MB non-SIMD) |
| Web JS glue (`tasmee.js`/`live.js` etc.) | ~50 KB source | small | not yet built into app |

### Scenarios (estimates, not yet built into an APK)

1. **Replace Whisper plugin/model with Golden native plugin (or WASM) while keeping Pyodide for the existing FastAPI APIs:** remove 74.76 + 25.49 + 18.58 = **118.83 MB**; add model ~20.09 MB + spans ~0.37 MB + native `.so` ~0.2 MB for two ABIs (or ~0.11 MB WASM) ≈ **20.7 MB**. Net saving ≈ **98.2 MB** → estimated APK **≈37 MB** (if `model.tsm` is deflated in the APK; if stored uncompressed because of mmap/asset loading, **≈41.5 MB**). That is **~70–73% smaller** than 135.2 MB.
2. **Also remove Pyodide (port remaining FastAPI endpoints/DB logic to JS/Kotlin — a much larger rewrite):** subtract another 13.01 MB → estimated **≈24–28 MB** (~80% smaller). Not recommended as a first phase because of the feature-preservation risk; scenario 1 already meets the size goal and keeps all existing behavior.
3. **Desktop:** remove the 78 MiB Whisper model download and `pywhispercpp`/whisper.cpp dependency; bundle/download the 24.6 MB `model.tsm` (≈20.1 MB compressed) or require a one-time ~20 MB download → app payload reduced by roughly **53–57 MB** vs the current model weight alone (and RAM 263→92 MB).

On-device CPU: Golden upstream reports ~86 ms per 0.64 s audio step on a low-end phone (~7.4× realtime, one big core) and ~30 ms model load, vs Whisper's multi-second chunks on host CPU; Phase 2 must measure a real APK on a phone.

---

## 8. Licence / attribution verdict (Phase 1)

**Verdict: compliant — no blocker to bundling Golden in the MIT app, provided the attribution files are shipped.** Details and exact text are in `docs/eval/golden-attribution/ATTRIBUTION-insert-proposed.md`.

- **Golden engine code:** Unlicense (public domain). Tasmee3's own MIT code stays MIT; we will credit Golden anyway.
- **Golden model weights (`model.tsm`):** CC BY-SA 4.0. Shipping the **unmodified** file alongside MIT app code is a collection, not an adaptation, per Golden's own `MODEL_LICENSE.md` and standard CC reading. Required:
  1. credit exactly **“Tasmee model by Golden Quran (https://github.com/Golden-Quran/tasmee-engine), CC BY-SA 4.0”**;
  2. link to CC BY-SA 4.0 and ship the licence text / URI;
  3. ship Golden's `NOTICE` verbatim, including all training-data credits (EveryAyah as published by Tarteel AI — CC BY 4.0; Tarteel user recordings — dataset card CC0-1.0 / loading script CC BY-SA 4.0; `obadx/qdat` MIT; `obadx/qdat_bench` Apache-2.0; Maghraby et al. — CC BY 4.0) and third-party notices (icefall, sherpa-onnx, kaldi-native-fbank, ONNX Runtime, Cephes);
  4. do not DRM/encrypt the model or add licence restrictions;
  5. if weights are ever modified, converted (e.g. re-quantized) or retrained, release the derived weights under CC BY-SA 4.0 and indicate changes. We currently do not modify them and verify SHA-256.
- **`word_spans.json` / `tokens.txt`:** derived from Tanzil Quran Text (Uthmani 1.1), CC BY 3.0 → attribute Tanzil Project and link CC BY 3.0; existing Tanzil credit must be extended to cover these derived tables.
- **Prepared files:** `docs/eval/golden-attribution/TasmeeEngine-NOTICE.txt` (verbatim), `TasmeeEngine-MODEL_LICENSE.md` (verbatim), `CC-BY-SA-4.0.txt` (full legalcode text downloaded from creativecommons.org), and the proposed insert for `tasmee3/data/ATTRIBUTION.md` + in-app footer/About credit. In Phase 2 these must go into desktop installer data and mobile `www` assets (APK `assets/public/...`), plus README/ATTRIBUTION. No shipped app files were changed now.

---

## 9. Recommendation / what Phase 2 would involve (awaiting approval)

**Recommendation:** do not switch the shipped engine blindly. The results are mixed: Golden is decisively better on clean-recitation false alarms, speed, size and noise/pause/fast-pace robustness, but it has material gaps in catching/annotating some deliberate mistakes and in live-session recovery. If the priority is a smaller, faster, much quieter (fewer false red marks) app, Golden is the better engine *after* app-layer mitigation of its gaps. Because catching `الضالين` ض↔ظ mistakes and handling extra/skipped ayat/similar-verse slips are core to Tasmee3, this needs your explicit go/no-go decision.

If you approve Phase 2, the plan would be:

1. **Desktop:** replace `QuranTranscriber`/`pywhispercpp` with the Golden Python `tasmee` package (native library bundled, no 78 MiB Whisper model). Keep the existing FastAPI app, UI, mistakes/drill, adhkar, wird, update checker, brown/gold brand. Build an adapter mapping Golden word statuses to the app's fields; add app-side recovery for pending/incomplete sessions, extra-word detection (compare expected sequence against Golden word filling/heard), similar-verse slip notice via Golden's whole-mushaf locator/phoneme transcript, and yellow `harakat` reasons (`vowel`/`madd`/`ghunnah`/`qalqalah`) mapping to the app's yellow display; preserve "not a replacement for a teacher" disclaimer and never overclaim.
2. **Android:** replace `tasmee-whisper` plugin + `ggml-whisper*-q8_0.bin` + `libc++_shared` with Golden native JNI/Kotlin (built for arm64-v8a/armeabi-v7a/x86_64; `minSdk` 26 already ≥ Golden's 24) or Golden WASM in the WebView; keep the existing SPA/Capacitor/Pyodide APIs unless we choose the larger Pyodide-removal project. Adapt live chunking/progressive UI to Golden statuses; ensure 1 s lead silence; add recovery/missing-extra/slip handling. Remove Whisper assets/native libs, ship the Golden licence/NOTICE files, verify APK/AAB sizes and signed release with the same keystore, bump version/versionCode, upload `Tasmee3-Android.apk`, verify update banner from v1.0.1, update CI and run the responsive/smoke suites + real latency/size measurements. Also remove the Whisper model attribution and add Golden's to ATTRIBUTION/README/footer.
3. **Tests:** rerun full pytest, all existing eval tracks, new comparisons, responsive suite (199 checks), headless smoke test, build signed artifacts, report exact before/after numbers. On-device latency still needs a real Android phone (this environment has no KVM/device); report host + arm64 build measurements and note any on-device validation still required.

If you prefer, alternatives are: (a) wait for upstream Golden fixes / contribute fixes for extra/stall/ض-ظ handling first; (b) switch only the desktop engine where UI behavior can be adapted, keep Android Whisper until gaps are closed; (c) choose a hybrid/guardrailed Phase 2 as above. **No Phase 2 work has started; awaiting your decision.**

---

## 10. Reproduction

```bash
# Golden checkout used (already cloned/built in this workspace):
#   /tmp/opencode/golden-tasmee @ 893b2f7b7064dda9589653cbb3ae188a8e8b6853 (v0.8.1)
# Python extension built there; native arm64 lib built with NDK 30:
#   cmake -S android/tasmee/src/main/cpp -B /tmp/opencode/golden-android-arm64 \
#     -DCMAKE_TOOLCHAIN_FILE=$ANDROID_HOME/ndk/30.0.15729638/build/cmake/android.toolchain.cmake \
#     -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-24 -DCMAKE_BUILD_TYPE=Release
#   strip --strip-unneeded libtasmee.so
cd /home/mohamed/tasmee3-quran
GOLDEN_ROOT=/tmp/opencode/golden-tasmee .venv/bin/python scripts/eval_golden.py \
  2>&1 | tee docs/eval/golden-head-to-head-phase1.log
```

Outputs:
- `docs/eval/golden-head-to-head-phase1.json` — full per-case results, timings, resource usage, sizes, substitution probe
- `docs/eval/golden-head-to-head-phase1.log` — console output
- `docs/eval/golden-attribution/` — prepared licence/NOTICE files and attribution insert
- `scripts/eval_golden.py` — reproducible harness (builds `tmp_eval/golden_eval/wav/*` variants)

No files under `tasmee3/`, `mobile/`, `tests/` or `main` were modified. Branch `eval/golden-tasmee` holds only the evaluation script and this report/attribution folder.
