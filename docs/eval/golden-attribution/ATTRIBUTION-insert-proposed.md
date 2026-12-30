# Proposed attribution / licence files for a future Phase 2 (not yet shipped)

> **Status:** Phase 1 licence verification artefact only. Nothing in the shipped app (`main`)
> has been modified. The model in question is **unmodified** Golden Quran `model.tsm`
> (SHA-256 `5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c`, 24,594,952 bytes,
> Golden Quran tasmee-engine commit `893b2f7b7064dda9589653cbb3ae188a8e8b6853`, v0.8.1).

## Licence verdict

| Layer | Licence | Obligation if bundled unchanged |
|---|---|---|
| Tasmee Engine code (`c/`, JNI/Kotlin/Swift/JS wrappers, Python wrapper) | **Unlicense** (public domain) | None legally; credit Golden Quran / link as good practice. |
| `model.tsm` weights (and identical ONNX weights) | **CC BY-SA 4.0** | Credit exactly: **“Tasmee model by Golden Quran (https://github.com/Golden-Quran/tasmee-engine), CC BY-SA 4.0”**; link to the licence; ship the licence text (or URI) and keep the training-data credits in `NOTICE`; ship the weights unmodified (or release any modified/retrained/converted weights under CC BY-SA 4.0); no DRM/additional restrictions on the model. |
| `word_spans.json`, `tokens.txt` (phoneme/word-span tables) | Derived from **Tanzil Quran Text (Uthmani 1.1)**, **CC BY 3.0** | Credit the Tanzil Project, link CC BY 3.0, state that the tables are derived from Tanzil Uthmani text. |
| Training-data credits in Golden's `NOTICE` | CC BY 4.0 / CC BY-SA 4.0 / MIT / Apache-2.0 notices | Keep Golden's `NOTICE` verbatim and ship it with the model. |
| Tasmee3 application code | **MIT** | Remains MIT. An unchanged model shipped alongside the app is a collection, not an adaptation of the app; CC BY-SA's ShareAlike applies to the model, not to Tasmee3's MIT code. |

The model does **not** taint the MIT application code as long as it is not modified/retrained.
If the model weights are ever converted to another format or modified, that derived model must
be released under CC BY-SA 4.0 and the fact of modification indicated; Tasmee3's own code can
still remain MIT.

## Files that must ship with the model (offline)

Copy these three files into the future app package (desktop installer + mobile web assets,
e.g. `licenses/`), without editing them:

- `docs/eval/golden-attribution/TasmeeEngine-NOTICE.txt` (copied verbatim from Golden's `NOTICE`)
- `docs/eval/golden-attribution/TasmeeEngine-MODEL_LICENSE.md` (Golden's `MODEL_LICENSE.md`)
- `docs/eval/golden-attribution/CC-BY-SA-4.0.txt` (Creative Commons Attribution-ShareAlike 4.0 International legalcode text)

Also record the model file hash next to the shipped `model.tsm`:
`5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c`.

## Exact insert for `tasmee3/data/ATTRIBUTION.md`

```markdown
## 6. Tasmee Speech Recognition Engine & Model (Golden Quran)

- **Engine:** [Tasmee Engine](https://github.com/Golden-Quran/tasmee-engine) by Golden Quran
  (commit `893b2f7b7064dda9589653cbb3ae188a8e8b6853`, v0.8.1), released into the public domain
  under the **Unlicense**. The native/WebAssembly engine compiles the repository's C sources.
- **Model weights:** `Sources/TasmeeEngine/Model/tasmee/model.tsm`, **24,594,952 bytes**,
  SHA-256 `5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c`, shipped
  **unmodified**, licensed under **Creative Commons Attribution-ShareAlike 4.0 International
  (CC BY-SA 4.0)** — https://creativecommons.org/licenses/by-sa/4.0/ .
  Required credit: **“Tasmee model by Golden Quran
  (https://github.com/Golden-Quran/tasmee-engine), CC BY-SA 4.0”**.
  The full CC BY-SA 4.0 licence text is bundled at `licenses/CC-BY-SA-4.0.txt`; Golden's
  model licence notice is bundled at `licenses/TasmeeEngine-MODEL_LICENSE.md`.
- **Phoneme and word-span tables:** `word_spans.json` and `tokens.txt` are derived from the
  Tanzil Quran text (see section 1, CC BY 3.0). The Tanzil Project credit and licence above
  also cover these derived tables.
- **Training-data and third-party credits:** see the verbatim Golden Quran `NOTICE` at
  `licenses/TasmeeEngine-NOTICE.txt`, including EveryAyah recitations as published by Tarteel
  AI (CC BY 4.0), Tarteel user recordings (CC0-1.0 / CC BY-SA 4.0), `obadx/qdat` (MIT),
  `obadx/qdat_bench` (Apache-2.0), and Maghraby et al. (CC BY 4.0), plus icefall, sherpa-onnx,
  kaldi-native-fbank, ONNX Runtime and Cephes notices.
```

## In-app credit text (Arabic footer / “About” screen)

```html
<p class="footer-sub">
  نموذج التسميع الصوتي: <a href="https://github.com/Golden-Quran/tasmee-engine" target="_blank" rel="noopener">Tasmee model by Golden Quran</a>
  (CC BY-SA 4.0) • النص القرآني وجداول الكلمات المشتقة منه من
  <a href="https://tanzil.net" target="_blank" rel="noopener">مشروع تنزيل</a> (CC BY 3.0) •
  خط Amiri Quran
</p>
```

Also add the English credit string verbatim somewhere user-visible (an About/Licences sheet is
suitable): `Tasmee model by Golden Quran (https://github.com/Golden-Quran/tasmee-engine), CC BY-SA 4.0`.

## Shipping checks for Phase 2 (only if approved)

1. Copy the unmodified `model.tsm`; verify SHA-256 equals
   `5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c` in the build script.
2. Bundle `TasmeeEngine-NOTICE.txt`, `TasmeeEngine-MODEL_LICENSE.md`, `CC-BY-SA-4.0.txt` in the
   APK/AAB assets and desktop installer (include in PyInstaller dataspec / mobile `build-web.mjs`).
3. Update `tasmee3/data/ATTRIBUTION.md`, `README.md` “License & Attribution”, and the in-app
   footer/credits. Keep the model free of DRM/extra licence terms.
4. Update `LICENSE` / NOTICE wording only to clarify that third-party model weights retain
   CC BY-SA 4.0; keep the Tasmee3 code under MIT.
5. Remove Whisper's model attribution/runtime (`tarteel-ai/whisper-base-ar-quran`,
   `ggml-whisper-base-ar-quran-q8_0.bin`, `whisper.cpp`, `pywhispercpp`, `tasmee-whisper`) from
   the shipped mobile bundle once Golden replaces it; keep the Tanzil, Hisn al-Muslim and
   Amiri Quran credits unchanged.
