# Data & Model Attribution

## 1. Quranic Text (Bundled)
- **Source:** [Tanzil Project](https://tanzil.net)
- **Files:**
  - `data/quran-uthmani.xml` — Tanzil Quran Text (Uthmani, Version 1.1), downloaded verbatim from `https://tanzil.net/pub/download/index.php?quranType=uthmani&outType=xml&marks=true&sajdah=true&rub=true&agree=true`
  - `data/quran-data.xml` — Tanzil Quran Metadata (Version 1.0), downloaded verbatim from `https://tanzil.net/res/text/metadata/quran-data.xml`
- **Copyright:** Copyright (C) 2007–2026 Tanzil Project
- **License:** Creative Commons Attribution 3.0 Unported (CC BY 3.0)
- **Terms:** Distributed verbatim without modification. For updates and verification, visit [https://tanzil.net/updates/](https://tanzil.net/updates/).

## 2. Speech Recognition Model (Downloaded on First Run, Not Committed)
- **Base Fine-Tuned Model:** [`tarteel-ai/whisper-base-ar-quran`](https://huggingface.co/tarteel-ai/whisper-base-ar-quran) by Tarteel AI (fine-tuned from OpenAI Whisper Base)
- **License:** Apache License 2.0
- **Quantized GGML Conversion (`q8_0`, 81,768,585 bytes):**
  - Primary mirror: [`lebiggy/whisper-base-ar-quran-ggml`](https://huggingface.co/lebiggy/whisper-base-ar-quran-ggml) (`ggml-whisper-base-ar-quran-q8_0.bin`)
  - Fallback mirror: [`usamaeltmsah/quran-whisper-base-ggml`](https://huggingface.co/usamaeltmsah/quran-whisper-base-ggml) (`ggml-quran-base-q8_0.bin`)
  - Verified SHA-256: `72194195f7d280adebec57acf2c6e01e209484322ec1cec21c275a3c0b1e3d77`
- **Runtime:** [`whisper.cpp`](https://github.com/ggml-org/whisper.cpp) via [`pywhispercpp`](https://github.com/absadiki/pywhispercpp) (MIT License)

## 3. Quranic Typography Font (Bundled Locally for Offline Use)
- **Font:** [Amiri Quran](https://github.com/aliftype/amiri) (`tasmee3/static/fonts/AmiriQuran-Regular.ttf`, 134 KB)
- **Author:** Khaled Hosny / The Amiri Project Authors
- **License:** SIL Open Font License 1.1 (`tasmee3/static/fonts/AmiriQuran-OFL.txt`)

## 4. Reference & Evaluation Audio (On-Demand / Local Eval Only, Never Bundled)
- On-demand single-ayah playback ("اسمع الآية صح") and local Gate 4 evaluation samples use [EveryAyah.com](https://everyayah.com) (Mahmoud Khalil Al-Husary and Mishary Rashid Alafasy). No recitation audio is committed or bundled in the repository.
