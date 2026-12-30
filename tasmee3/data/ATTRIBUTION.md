# Data & Model Attribution

## 1. Quranic Text & Derived Phoneme Tables (Bundled)
- **Source:** [Tanzil Project](https://tanzil.net)
- **Files:**
  - `tasmee3/data/quran-uthmani.xml` — Tanzil Quran Text (Uthmani, Version 1.1), downloaded verbatim from `https://tanzil.net/pub/download/index.php?quranType=uthmani&outType=xml&marks=true&sajdah=true&rub=true&agree=true`
  - `tasmee3/data/quran-data.xml` — Tanzil Quran Metadata (Version 1.0), downloaded verbatim from `https://tanzil.net/res/text/meta/quran-data.xml`
  - `tasmee3/data/word_spans.json` and `tasmee3/data/tokens.txt` — phoneme and word-span tables derived from Tanzil Quran Text (Uthmani, Version 1.1) via Golden Quran Tasmee Engine
- **Copyright:** Copyright (C) 2007–2026 Tanzil Project
- **License:** Creative Commons Attribution 3.0 Unported (CC BY 3.0)
- **Terms:** Distributed verbatim without modification (with derived phoneme/word-span tables covered by CC BY 3.0). For updates and verification, visit [https://tanzil.net/updates/](https://tanzil.net/updates/).

## 2. Tasmee Speech Recognition Engine & Model (Golden Quran)
- **Engine:** [Tasmee Engine](https://github.com/Golden-Quran/tasmee-engine) by Golden Quran (commit `893b2f7b7064dda9589653cbb3ae188a8e8b6853`, v0.8.1), released into the public domain under the **Unlicense**. The native C/Android engine compiles the repository's C11 sources.
- **Model weights:** `model.tsm` (`Sources/TasmeeEngine/Model/tasmee/model.tsm`), **24,594,952 bytes**, verified SHA-256 `5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c`, shipped **unmodified**, licensed under **Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)** — https://creativecommons.org/licenses/by-sa/4.0/.
- **Required credit:** **“Tasmee model by Golden Quran (https://github.com/Golden-Quran/tasmee-engine), CC BY-SA 4.0”**.
- **Bundled offline licence files:**
  - `tasmee3/data/licenses/CC-BY-SA-4.0.txt` (full Creative Commons Attribution-ShareAlike 4.0 International legalcode)
  - `tasmee3/data/licenses/TasmeeEngine-MODEL_LICENSE.md` (Golden Quran model licence notice, verbatim)
  - `tasmee3/data/licenses/TasmeeEngine-NOTICE.txt` (verbatim Golden Quran `NOTICE`, including all training-data credits: EveryAyah as published by Tarteel AI — CC BY 4.0; Tarteel user recordings — dataset card CC0-1.0 / loading script CC BY-SA 4.0; `obadx/qdat` MIT; `obadx/qdat_bench` Apache-2.0; Maghraby et al. — CC BY 4.0; plus icefall, sherpa-onnx, kaldi-native-fbank, ONNX Runtime, and Cephes notices)
- **Collection notice:** Tasmee3's own application source code remains under the MIT License; the unmodified `model.tsm` weights are distributed alongside the application under CC BY-SA 4.0 with no DRM or additional restrictions.

## 3. Quranic Typography Font (Bundled Locally for Offline Use)
- **Font:** [Amiri Quran](https://github.com/aliftype/amiri) (`tasmee3/static/fonts/AmiriQuran-Regular.ttf`, 134 KB)
- **Author:** Khaled Hosny / The Amiri Project Authors
- **License:** SIL Open Font License 1.1 (`tasmee3/static/fonts/AmiriQuran-OFL.txt`)

## 4. Reference & Evaluation Audio (On-Demand / Local Eval Only, Never Bundled)
- On-demand single-ayah playback ("اسمع الآية صح") and local evaluation samples use [EveryAyah.com](https://everyayah.com) (Mahmoud Khalil Al-Husary and Mishary Rashid Alafasy). No recitation audio is committed or bundled in the repository.

## 5. Adhkar Text — Hisn al-Muslim («حصن المسلم», Bundled Verbatim)
- **Source:** [`asellam/HisnElMuslim`](https://github.com/asellam/HisnElMuslim) (`hisn.json`, commit `872764ca013116c905f7fc9c3dc972c27cd37d4a`, 2021-08-03), containing all 133 chapters (302 adhkar with diacritics, repeat counts, and hadith references) of the book *حصن المسلم* (Hisn al-Muslim) by Sheikh Sa'id bin Ali bin Wahf al-Qahtani.
- **Bundled File:** `tasmee3/data/hisn-al-muslim.json` (193,750 bytes, distributed verbatim without altering any dhikr text).
- **Copyright:** Copyright (c) 2021 Abdellah SELLAM
- **License:** MIT License (`https://github.com/asellam/HisnElMuslim/blob/main/LICENSE.md`).
