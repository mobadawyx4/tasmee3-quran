<p align="center">
  <img src="docs/brand/readme-header.png" alt="سمّع (Tasmee3) — مصحف التسميع الشخصي" width="880" />
</p>

<p align="center">
  <strong>سمّع (Tasmee3) — مصحف التسميع الشخصي: اقرأ من حفظك واحصل على تصحيح كلمة بكلمة دون إنترنت.</strong><br/>
  <em>Offline, privacy-first Quran recitation checker: recite from memory, get word-by-word correction — no account, no cloud, your voice never leaves your device.</em>
</p>

<p align="center">
  <a href="https://github.com/mobadawyx4/tasmee3-quran/actions/workflows/ci.yml"><img src="https://github.com/mobadawyx4/tasmee3-quran/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-6b4423.svg" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-6b4423.svg" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/Offline-100%25%20Local-b48428.svg" alt="100% Offline" />
</p>

> **تنبيه مهم (Important Notice):** يفحص «سمّع» **الكلمات واحتمالات التشكيل فقط**. لا يحكم البرنامج على أحكام التجويد (كطول المد، أو الغنة، أو الإخفاء، أو الإدغام، أو المخارج)، وهو أداة مساعدة للحفظ والمراجعة وليس بديلاً عن الشيخ أو المعلم.
>
> **Scope Disclaimer:** Tasmee3 checks **word recall and possible diacritics (tashkeel) only**. It does **not** judge tajweed rules (madd length, ghunna, ikhfa, idgham, makharij, etc.) and is a memorization aid — not a replacement for a qualified Quran teacher.

---

## تطبيق الأندرويد — Android App

<p align="center">
  <a href="https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk">
    <img src="https://img.shields.io/badge/Android-تحميل%20التطبيق%20(APK)-6b4423?style=for-the-badge&logo=android&logoColor=white" alt="تحميل تطبيق سمّع للأندرويد" />
  </a>
  <a href="https://github.com/mobadawyx4/tasmee3-quran/releases/latest">
    <img src="https://img.shields.io/badge/GitHub-الإصدارات%20والملاحظات-b48428?style=for-the-badge&logo=github&logoColor=white" alt="إصدارات GitHub" />
  </a>
</p>

**رابط التحميل المباشر (أحدث إصدار):** <https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk> (أو رابط الإصدار الحالي: <https://github.com/mobadawyx4/tasmee3-quran/releases/download/v1.0.1/Tasmee3-Android.apk>)

الإصدار الحالي: **1.0.1 (versionCode 2)** — الحجم: **135,199,541 bytes (128.9 MiB)** — يتطلب أندرويد 8.0 أو أحدث (arm64-v8a). الإصدار 1.0.1 يصلح عرض الواجهة على جميع الهواتف (شريط تنقل 2×2، شاشة بداية موسّطة، هوامش آمنة، لمس ≥ 44px) ويثبَّت فوق 1.0.0 دون فقدان البيانات — التفاصيل في [docs/releases/android-v1.0.1.md](docs/releases/android-v1.0.1.md).

### طريقة التثبيت على الهاتف (لأي شخص)

1. افتح رابط التحميل السابق على هاتف الأندرويد واضغط **تحميل** (أو نزّل ملف `Tasmee3-Android.apk`).
2. بعد انتهاء التحميل افتح الملف من شريط التنزيلات أو من تطبيق «الملفات».
3. إذا ظهرت رسالة تطلب السماح بالتثبيت من هذا المصدر، اضغط **الإعدادات** ثم فعّل **السماح بتثبيت التطبيقات من هذا المصدر**، ثم ارجع واضغط **تثبيت**.
4. افتح تطبيق **«سمّع»** (Same3) من الشاشة الرئيسية.
5. عند أول استخدام للتسميع اضغط **السماح** لطلب الميكروفون.
6. يعمل التسميع والأذكار والورد القرآني **دون إنترنت**. الاستماع لآية محددة يحتاج اتصالاً في المرة الأولى فقط لتنزيل الصوت ثم يُحفظ على الجهاز.

### التحديثات

- عند فتح التطبيق يتحقق تلقائياً (بصمت ودون إزعاج عند انقطاع الإنترنت) من وجود إصدار أحدث على GitHub، وكذلك يمكنك الضغط على **الإعدادات ← التحقق من وجود تحديث**.
- عند توفر إصدار جديد يظهر تنبيه **«يوجد تحديث جديد»** مع زر **«تحميل التحديث»**. التحديث اختياري ولا يوقف التطبيق.
- تثبيت التحديث فوق النسخة القديمة **يحافظ على بياناتك** (السجل والإعدادات) لأن اسم الحزمة ومفتاح التوقيع يبقيان ثابتين. لا تحذف التطبيق القديم قبل التحديث.
- تفاصيل البناء والتوقيع ورفع الإصدارات الجديدة في [mobile/README.md](mobile/README.md).

### iOS (آيفون)

مشروع iOS كامل وجاهز (Capacitor + إضافة whisper.cpp الأصلية + أذونات الميكروفون والتشغيل في الخلفية) في `mobile/ios/`، ويحتاج إلى جهاز macOS مع Xcode وحساب Apple Developer للتوقيع والبناء أو النشر على App Store.

---

## Installation & Quick Start — التثبيت والتشغيل السريع

**Requirement:** Python 3.11+.

```bash
git clone https://github.com/mobadawyx4/tasmee3-quran.git
cd tasmee3-quran
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m tasmee3
```

Open **http://127.0.0.1:8765**. On first launch, click **«تحميل النموذج»** once (~78 MiB, SHA-256 verified); after that Tasmee3 works fully offline.

*Alternative: one-command installers are in the repository (`install.sh` for Linux/macOS, `install.ps1` / `install.bat` for Windows).*

### Troubleshooting
- **No Python 3.11+?** Install it from [python.org](https://www.python.org/downloads/) (Windows: tick “Add python.exe to PATH”) or your package manager, then re-run the steps above.
- **Microphone blocked?** Allow microphone access for `http://127.0.0.1:8765` in your browser, then reload the page.
- **Port 8765 busy?** Close the other app or use another port: `tasmee3 --port 8766` (then open `http://127.0.0.1:8766`).

---

## لقطات من التطبيق / Screenshots

| الصفحة الرئيسية (Home — Light) | صفحة المصحف (Mushaf Page — Light) |
| :---: | :---: |
| ![الصفحة الرئيسية](docs/screenshots/home-light.png) | ![صفحة المصحف](docs/screenshots/mushaf-light.png) |

| الوضع المباشر أثناء التلاوة (Live Mode — Light) | التلميح الذهبي أثناء التلاوة (Live Hint) |
| :---: | :---: |
| ![الوضع المباشر](docs/screenshots/live-mode-light.png) | ![التلميح في الوضع المباشر](docs/screenshots/live-hint-light.png) |

| شاشة النتائج — الوضع النهاري (Results — Light) | شاشة النتائج — الوضع الليلي (Results — Dark) |
| :---: | :---: |
| ![شاشة النتائج - نهاري](docs/screenshots/results-light.png) | ![شاشة النتائج - ليلي](docs/screenshots/results-dark.png) |

| صفحة «أخطائي» والتدريب (Mistakes & Drill) | تنبيه تشابه الآيات (Similar-Verse Slip) |
| :---: | :---: |
| ![صفحة أخطائي](docs/screenshots/mistakes-light.png) | ![تنبيه تشابه الآيات](docs/screenshots/similar-slip-dark.png) |

| فئات الأذكار — حصن المسلم (Adhkar — Light) | شاشة قراءة وعدّ الأذكار (Adhkar Counter) |
| :---: | :---: |
| ![فئات الأذكار](docs/screenshots/adhkar-categories-light.png) | ![عدّاد الأذكار](docs/screenshots/adhkar-reader-light.png) |

| إتمام أذكار الصباح (Adhkar Complete — Light) | إتمام أذكار الصباح (Adhkar Complete — Dark) |
| :---: | :---: |
| ![إتمام أذكار الصباح - نهاري](docs/screenshots/adhkar-complete-light.png) | ![إتمام أذكار الصباح - ليلي](docs/screenshots/adhkar-complete-dark.png) |

| الورد القرآني — المصحف بالصفحات (Quran Wird — Light) | الورد القرآني — الوضع الليلي (Quran Wird — Dark) |
| :---: | :---: |
| ![الورد القرآني - نهاري](docs/screenshots/quran-wird-light.png) | ![الورد القرآني - ليلي](docs/screenshots/quran-wird-dark.png) |

| الورد القرآني — الجوال (Quran Wird Mobile — Light) | الورد القرآني — الجوال ليلي (Quran Wird Mobile — Dark) |
| :---: | :---: |
| ![الورد القرآني للجوال - نهاري](docs/screenshots/quran-wird-mobile-light.png) | ![الورد القرآني للجوال - ليلي](docs/screenshots/quran-wird-mobile-dark.png) |

---

## المميزات الرئيسية (العربية)

- **الوضع المباشر (Live Mode):** تتكشف الكلمات الصحيحة باللون البني الدافئ في مكانها على صفحة المصحف أثناء القراءة (مع بقاء بقية النص مخفياً مع الحفاظ على توزيع السطور وأرقام الآيات). عند الخطأ يُسطَّر بالأحمر ويصدر تنبيه صوتي هادئ مرة واحدة فقط دون إيقافك (في الوضع العادي)، مع إمكانية التلميح (**«لمّح لي»**) باللون الذهبي أو التخطي (**«تخطي»**)، ومسامحة التكرار والتصحيح الذاتي.
- **تسميع أعمى حقيقي (Blind Transcription):** يستمع نموذج التعرف الصوتي لتلاوتك **دون أن يُعطى نص الآية مسبقاً**، حتى لا ينسخ الآية الصحيحة ويُخفي أخطاءك الحقيقية.
- **مقارنة على طبقتين دائماً:**
  - **الطبقة الأولى (الكلمات):** معالجة دقيقة للرسم العثماني مقابل الإملائي (مثل «الرحمن/الرحمان»، «الصلوة/الصلاة»، «يَـٰٓأَيُّهَا/يا أيها»، «فِى مَا/فِيمَا»، الهمزة المتوسطة `ـٔ`، وعلامات الوقف، والبسملة والاستعاذة)، ثم محاذاة كلمة بكلمة لتحديد الكلمات الصحيحة والناقصة أو المُبدَلة أو الزائدة.
  - **الطبقة الثانية (التشكيل):** مقارنة حركات كل حرف للكلمات المطابقة، وعرض الفروق دائماً كـ **«احتمال خطأ في التشكيل» (أصفر متقطع)** وليس كخطأ مؤكد، عبر ثلاثة مستويات للصرامة (**خفيف** / **عادي** / **صارم**).
- **الصدق في درجة الثقة:** الكلمات التي تقل ثقة النموذج فيها تظهر باللون الأصفر «غير متأكد — استمع مجدداً» بدلاً من تظليلها كخطأ مؤكد.
- **أدوات مراجعة الحفظ:** اضغط على أي كلمة خاطئة للاستماع للآية الصحيحة عند الطلب، وراجع أخطاءك المتكررة في صفحة **«أخطائي»** مع وضع **«تدرّب على أخطائي»** الذي يبدأ قبل كل خطأ ببضع كلمات، مع كشف ذكي عند الانتقال إلى آية متشابهة.
- **تذكيرات محلية دون إنترنت (أندرويد وسطح المكتب):** إشعارات اختيارية بالكامل (معطّلة افتراضياً من الإعدادات، دون خادم أو حساب) لأذكار الصباح والمساء (تبديل ووقت مستقل لكل منهما) وللورد القرآني («وقت وردك القرآني») مع تذكير متابعة لطيف لمرة واحدة إن لم يكتمل الورد بعد مدة قابلة للتعديل (افتراضياً ٣ ساعات، ويمكن إيقافه)، وتخطّي تلقائي لتذكير اليوم عند إتمامه، وفتح مباشر للقسم أو موضع التوقف عند النقر، مع دعم إعادة الجدولة بعد إعادة التشغيل وتحديث التطبيق وزر «اختبار الإشعار».
- **قسم الأذكار والورد اليومي («الأذكار»):** 12 فئة من كتاب **حصن المسلم** (أذكار الصباح، المساء، النوم، الاستيقاظ، بعد الصلاة، المسجد والبيت والخلاء، السفر، الطعام، الوضوء، أدعية الكرب والهم، الرقية الشرعية، وأذكار متنوعة) بنصوصها ومصادرها وعدد تكراراتها دون أي تعديل؛ مع شاشة قراءة هادئة وزر عدّ دائري بحلقة تقدّم وحفظ محلي لاستئناف القراءة، ومؤشر للورد اليومي وسلسلة الأيام المتتالية (صباح + مساء)، وخيار تذكير محلي عبر إشعارات المتصفح (معطّل افتراضياً).
- **الورد القرآني ومتابعة الختمة:** مصحف المدينة كامل (٦٠٤ صفحات، ٣٠ جزءاً) بنص تنزيل العثماني وخط أميري قرآن في صفحة مصحف تملأ الشاشة، مع شريط علوي رفيع (اسم السورة، «صفحة X من ٦٠٤»، الجزء) وقلب سريع للصفحات بمناطق لمس واسعة على الحافتين (يسار = التالية، يمين = السابقة) والسحب والأسهم وأزرار ‹ › العائمة ولوحة المفاتيح (الأسهم و PageUp/PageDown) دون وميض إعادة تحميل؛ وزر **«الانتقال»** يفتح لوحة سفلية أنيقة للبحث باسم السورة/رقم الصفحة/الجزء مع شبكة الأجزاء (٣٠) والسور (١١٤) والانتقال لرقم صفحة والتحكم بحجم الخط (نهاري/ليلي محفوظ)؛ وشريط سفلي فيه زر **«علّم الصفحة كمقروءة»** (ينتقل تلقائياً للصفحة التالية) مع شريط تقدّم رفيع لورد اليوم («٣ من ٥ صفحات») يفتح ملخص الورد والختمة؛ وعلامة مرجعية ذهبية على الصفحة مع النقر على أي آية لحفظ موضع التوقف بدقة؛ وهدف يومي بعدد الصفحات أو ختمة في ٣٠/٦٠/٩٠ يوماً، وتقدّم اليوم وحالة **«أكملت ورد اليوم»** وسلسلة الأيام المتتالية، واستئناف القراءة من بطاقة **«أكمل من حيث توقفت»** في الرئيسية، ونسبة الختمة والصفحات المتبقية وتاريخ الإتمام المتوقع وعدّاد الختمات المكتملة، وتذكير محلي اختياري عبر إشعارات المتصفح (معطّل افتراضياً) — كل ذلك محلياً دون حساب.
- **خصوصية كاملة وعمل محلي دون إنترنت:** لا حسابات، لا سحابة، ولا تتبّع. يُحذف التسجيل الصوتي فور انتهاء الفحص تلقائياً. بعد تحميل النموذج لمرة واحدة فقط (~78 ميجابايت، بدون أي رمز أو حساب)، يعمل البرنامج بالكامل دون إنترنت (باستثناء الاستماع الاختياري لآية عند الضغط).

---

## Key Features (English)

- **Live Recitation Mode («الوضع المباشر»):** Streams overlapping pause-cut audio chunks (`~3–5s`, blind transcription, `~1.3s` mean CPU chunk latency measured locally on CPU) with progressive warm-brown word reveal in place while unreached words stay hidden with exact layout & ayah medallions preserved. Mistakes underline red with a single soft WebAudio beep and keep going without blocking (or lock pointer in `strict` mode); repetition and self-correction stay unpenalized; final reports reconcile chunk-boundary cuts against the RAM-only full recording before wiping audio immediately.
- **Strictly Blind ASR:** Runs `tarteel-ai/whisper-base-ar-quran` (GGML `q8_0`, ~78 MiB via `whisper.cpp` / `pywhispercpp`) locally on CPU with `initial_prompt=""` — never leaking the expected ayah to the model.
- **Two-Layer Comparison Engine:**
  1. **Layer 1 (Words):** Normalizes diacritics, Quranic waqf/annotation marks, letter forms, and Uthmani vs. Imla'i spellings (`الرحمن`/`الرحمان`, `الصلوة`/`الصلاة`, `يَـٰٓأَيُّهَا`/`يا أيها`, `فِى مَا`/`فِيمَا`, medial hamza `ـٔ`, Basmala/Isti'adha handling), then runs global dynamic-programming alignment (`correct`, `missing`, `extra`, `substituted`).
  2. **Layer 2 (Possible Diacritics):** Letter-by-letter tashkeel check on Layer-1 matched words, always reported as **possible (amber)** — never as certain red mistakes — across 3 strictness levels (`light`, `normal`, `strict`).
- **Confidence Honesty:** Extracts per-token probabilities directly from `whisper.cpp` (`_pywhispercpp`). Low-confidence words are marked **amber ("uncertain — listen again")** rather than red mistakes.
- **Memorization Tools:** Tap any mistake to compare expected vs. heard and play the correct single ayah on demand (`/api/listen`), gold next-word hints (**«لمّح لي»** with transparent `-0.35` deduction), local **«أخطائي»** recurring-mistakes log with **«تدرّب على أخطائي»** lead-in drill mode, and high-precision **similar-verse slip detection** across all 6,236 ayat.
- **Verified Full Quran Text:** Bundles official Tanzil Uthmani XML v1.1 (`114` surahs, `6,236` ayat) + Juz/Page metadata and verifies integrity on every startup, failing loudly if anything is missing.
- **Offline Local Notifications (Android & Desktop):** Fully offline, opt-in reminders (OFF by default in Settings, no server or account) for Morning Adhkar, Evening Adhkar (independent toggles and custom times), and daily Quran Wird («وقت وردك القرآني») with at most ONE gentle follow-up if incomplete (configurable delay, default 3h, can be disabled). Automatically skips today's reminder once completed, deep-links directly to the adhkar category or saved mushaf bookmark on tap, survives device reboot and app updates on Android, and includes a built-in "Test notification" button.
- **Offline Adhkar & Daily Wird («الأذكار»):** 12 curated categories from *Hisn al-Muslim* (Morning, Evening, Sleep, Waking, After Prayer, Mosque/Home/Restroom, Travel, Food, Wudu, Distress & Anxiety, Ruqyah, and Miscellaneous — 154 verbatim adhkar with repeat counts and hadith/virtue references). Includes a calm single-card reading screen with a circular tap-to-count progress ring, swipe/keyboard navigation, vibration-free completion state, local daily resume, a Home Daily Wird card with consecutive Morning+Evening streak tracking, and optional local-only browser notification reminders (OFF by default).
- **Offline Quran Daily Wird & Khatmah («الورد القرآني»):** Complete Madinah Mushaf (604 pages, 30 juz) using bundled Tanzil Uthmani text and local `Amiri Quran` typography in a full-height mushaf page with a slim topbar (surah name, «صفحة X من ٦٠٤», juz) and instant page turning via large edge tap zones (left = next, right = previous in RTL), swipe, floating ‹ › arrows, and keyboard (arrows + PageUp/PageDown) backed by page caching/prefetching; a searchable **«الانتقال»** bottom sheet for surahs, juz, page number, and font-size control; a bottom bar with one primary **«علّم الصفحة كمقروءة»** button that auto-advances plus a thin today-progress bar opening the wird/khatmah summary; and a gold bookmark ribbon on the page (tap any ayah to move it). Track a daily pages goal (default 5) or a 30/60/90-day khatmah, today's progress and **«أكملت ورد اليوم»** state, consecutive-day streak, exact page + ayah bookmark restored on reopen and surfaced in the Home **«أكمل من حيث توقفت»** card, khatmah percentage, remaining pages, estimated finish date at actual pace, completed-khatmah counter, and optional local-only browser notification reminder (OFF by default). Everything stays on-device with no account.
- **Privacy First & Offline:** Audio is processed locally and deleted immediately after checking unless explicitly enabled in settings. Zero external CDNs, trackers, or accounts. Starts in clean Light Mode (cream paper + warm brown) with Dark Mode remembered on toggle.

---

## Manual Setup & Developer Install

### Requirements
- Python 3.11+ (tested on Python 3.11/3.12 on Linux; macOS and Windows supported)
- Optional: `ffmpeg` (only needed if uploading MP3/WebM/OGG files; live microphone recording encodes 16 kHz mono PCM WAV directly in the browser)

### Setup & Run from a Clone
```bash
git clone https://github.com/mobadawyx4/tasmee3-quran.git
cd tasmee3-quran

python3 -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate
pip install -e .

tasmee3 --download-model
tasmee3
```

This starts the local server at `http://127.0.0.1:8765` and opens your browser. Available CLI options: `--port`, `--host`, `--no-browser`, `--download-model`.

### First-Run Model Download (No Account or Token Needed)
Model weights are **not** committed to this repository. Installers run `tasmee3 --download-model` automatically; if you launch without it, click **«تحميل النموذج»** in the app's top banner. Tasmee3 downloads the public ~78 MiB GGML `q8_0` conversion of `tarteel-ai/whisper-base-ar-quran` from Hugging Face with a live progress bar, verifies its SHA-256 checksum (`72194195f7d280adebec57acf2c6e01e209484322ec1cec21c275a3c0b1e3d77`), caches it locally, and runs completely offline thereafter.

### Running Tests
```bash
pip install -r requirements-dev.txt
pytest -v
```

### Windows Standalone Build (Maintainers)
The portable `Tasmee3.exe` is built on GitHub Actions (`windows-latest`) with PyInstaller using `packaging/tasmee3-windows.spec`; see `.github/workflows/windows.yml` (manual dispatch or `v*` tag). The workflow smoke-tests both the frozen executable and `install.ps1` on a clean Windows runner.

---

## Honest Evaluation Results

All benchmarks below were measured locally and offline using `scripts/evaluate.py` with strictly blind transcription (zero expected-text prompting). Numbers are reported verbatim without rounding in our favor.

### 1. Correct-Recitation False-Alarm Test (Professional Reciters — EveryAyah)
Tested across **12 passages** (Surahs 1, 2:1–5, 2:255 Ayat al-Kursi, 93, 103, 108, 109, 110, 112, 113, 114) by **2 reciters** (Mahmoud Khalil Al-Husary & Mishary Rashid Alafasy), totaling **311 expected words**:

| Metric | Measured Result |
| :--- | :--- |
| **Passages scoring 100.0 / 100 (0 red errors)** | **9 / 12** (including Ayat al-Kursi 50/50, Ad-Duha 40/40, Al-Fatiha Husary 29/29, Al-Kafirun 26/26) |
| **Layer 1 red word false alarms** | **7 / 311 words (2.25 per 100 words)** |
| **Amber uncertain flags** | **0 / 311 words (0.00 per 100 words)** |
| **Layer 2 possible diacritic flags (normal mode)** | **2 / 311 words (0.64 per 100 words)** *(11/12 passages with 0 flags)* |
| **Layer 2 possible diacritic flags (strict mode)** | **2 / 311 words (0.64 per 100 words)** |
| **Mean score (normal mode)** | **97.79 / 100** |

*Breakdown of the 7 Layer-1 false alarms:* 4 missing words on Alafasy Al-Fatiha 1:1–7 (Whisper skipped the rapid leading Basmala when merged with Ayah 2 in chunk 0); 2 substituted words on Husary 2:4 (`مِن قَبْلِكَ` transcribed as `مِنْكَ فَقَبْلِكَ`); 1 substituted word on Husary 103:3 (`ٱلصَّٰلِحَٰتِ` transcribed as `صَالِحَاتِ`).

### 2. Deliberate-Mistake Detection Test

| Benchmark | Detected | Rate | Notes |
| :--- | :---: | :---: | :--- |
| **Track B1 — Real Audio Spliced Mistakes (Blind ASR)** | **7 / 8** | **87.5%** | Missing ayat: 4/4 (100%); Substituted ayat: 2/2 (100%); Extra repeated ayat: 1/2 (50% — Whisper deduplicated an immediate identical repeat of `اللَّهُ الصَّمَدُ` inside a single chunk) |
| **Track B2 — Scripted Text Mistakes (Deterministic Engine)** | **20 / 20** | **100.0%** | Missing words: 5/5; Extra words: 5/5; Substituted words: 5/5; Wrong diacritics: 5/5 |

### 3. Not Measured Yet
- **Non-professional human microphone recitations** (varied rooms, laptop microphones, background noise, varied recitation speeds): **not measured yet**.

---

## Project Architecture & Size Discipline

- **Repository size:** ~6.3 MB (code, Tanzil XML text, Hisn al-Muslim JSON, local Amiri Quran font, brand SVGs, screenshots — no model weights or audio bundled).
- **Installed size (including ~78 MiB GGML model):** ~120–145 MB.
- See [DECISIONS.md](DECISIONS.md) for stack, model, chunking, logo, palette, and comparison design notes, [REVIEW.md](REVIEW.md) for the full end-to-end self code review audit, and [PROGRESS.md](PROGRESS.md) for gate-by-gate verification logs.

---

## License & Attribution

- **Tasmee3 Source Code:** [MIT License](LICENSE).
- **Quranic Text:** [Tanzil Quran Text (Uthmani, Version 1.1)](https://tanzil.net) and Tanzil Metadata (Version 1.0), Copyright (C) 2007–2026 Tanzil Project, distributed verbatim under **Creative Commons Attribution 3.0 (CC BY 3.0)**.
- **Adhkar Text:** [*Hisn al-Muslim* (`حصن المسلم`) JSON dataset](https://github.com/asellam/HisnElMuslim) (`asellam/HisnElMuslim`, commit `872764c`, **MIT License**), distributed verbatim without modification.
- **Speech Recognition Model:** [`tarteel-ai/whisper-base-ar-quran`](https://huggingface.co/tarteel-ai/whisper-base-ar-quran) by **Tarteel AI** (**Apache License 2.0**), GGML `q8_0` conversion hosted publicly on Hugging Face and executed via [`whisper.cpp`](https://github.com/ggml-org/whisper.cpp) / [`pywhispercpp`](https://github.com/absadiki/pywhispercpp) (MIT).
- **Quranic Font:** [Amiri Quran](https://github.com/aliftype/amiri) by Khaled Hosny / The Amiri Project Authors (**SIL Open Font License 1.1**).
- Full attribution details are in [tasmee3/data/ATTRIBUTION.md](tasmee3/data/ATTRIBUTION.md).

## تدقيق الخصوصية (Privacy Audit)

- **صفر تتبّع وتحليلات:** لا يحتوي التطبيق على أي حزم تحليلات أو تتبّع أو تقارير أعطال (لا Firebase، لا Sentry، لا Google Analytics، لا إعلانات).
- **يعمل في وضع الطيران (Offline-First):** التسميع الصوتي (Golden Quran Tasmee Engine)، الأذكار، الورد القرآني، والإشعارات المحلية تعمل ١٠٠٪ على الجهاز دون أي اتصال بالإنترنت.
- **الصوت لا يغادر جهازك أبداً:** التسجيلات الصوتية تُعالج محلياً داخل الذاكرة فقط، وتقارير «دي مش غلطة» نصية ومحلية بالكامل ولا تُرسل لأي خادم.
- **أذونات APK المعلنة في `AndroidManifest.xml`:**
  - `RECORD_AUDIO` / `MODIFY_AUDIO_SETTINGS`: للتسميع الصوتي ومعايرة الميكروفون فقط.
  - `POST_NOTIFICATIONS` / `SCHEDULE_EXACT_ALARM` / `RECEIVE_BOOT_COMPLETED`: اختيارية لتذكيرات الأذكار والورد (معطّلة افتراضياً).
  - `INTERNET` / `ACCESS_NETWORK_STATE`: تُستخدم فقط عند طلب الاستماع الأول لآية من EveryAyah (ثم تُحفظ محلياً) أو فحص التحديثات من GitHub Releases.
  - `FOREGROUND_SERVICE` / `FOREGROUND_SERVICE_MEDIA_PLAYBACK` / `WAKE_LOCK`: لتشغيل تلاوة الشيخ في الخلفية مع أزرار شاشة القفل.
- **المصادر والتراخيص:** النص القرآني من **Tanzil** (العثماني)، ومحرك ونموذج التسميع من **Golden Quran Tasmee Engine** (CC BY-SA 4.0).
