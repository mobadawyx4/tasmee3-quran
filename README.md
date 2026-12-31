# سمّع — Tasmee3

**مصحف التسميع الشخصي — اقرأ من حفظك واحصل على تصحيح كلمة بكلمة دون إنترنت.**

---

## التحميل والتثبيت

### أندرويد (موصى به — 36 MB فقط، أندرويد 8+)

**[تحميل Tasmee3-Android.apk (أحدث إصدار v1.5.1)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk)**

1. نزّل ملف `Tasmee3-Android.apk` على هاتفك.
2. افتح الملف واسمح بالتثبيت من هذا المصدر عند الطلب.
3. افتح «سمّع» وابدأ التسميع مباشرة — يعمل دون إنترنت، والتحديثات المستقبلية تظهر لك تلقائياً داخل التطبيق.

### ويندوز (Windows 10/11 — 64-bit)

**[تحميل Tasmee3-Windows-x64.zip (أحدث إصدار)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Windows-x64.zip)** — فكّ الضغط وشغّل `Tasmee3.exe`.

### تشغيل من المصدر (Linux / macOS / Windows)

```bash
git clone https://github.com/mobadawyx4/tasmee3-quran.git
cd tasmee3-quran
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m tasmee3
```

---

## ماذا يقدّم «سمّع»؟

- **تسميع مباشر كلمة بكلمة:** اقرأ من حفظك مع تنبيه صوتي خفيف وخط أحمر تحت الكلمة المخطوءة أو الناقصة، وحالة **«غير محكوم»** (كهرماني بلا صوت) عندما لا يكون المحرك واثقاً.
- **تسامح طبيعي مع التكرار والتصحيح الذاتي:** إعادة آخر كلمتين بعد الوقف للربط (الوقف والابتداء) أو تصحيح نفسك فوراً لا يُحسب خطأ ولا يخصم من درجتك.
- **زر «دي مش غلطة»:** اضغط على أي كلمة مُعلَّمة لتصفير الخطأ واستعادة درجتك، مع حفظ تقرير محلي قابل للتصدير أو المراجعة في الإعدادات.
- **الاستماع للشيخ (16 قارئاً):** اختر من 16 قارئاً (العفاسي، الحصري، المنشاوي، عبد الباسط، الغامدي، الشريم، المعيقلي، الجهني، السديس، الدوسري، القطامي، أيوب، الشاطري، الرفاعي، الحذيفي، العجمي) مع معاينة فورية، تكرار للآية (`×1/×3/×5/×10/∞`)، تحكم بالسرعة (`0.75×/1×/1.25×`)، وتشغيل متواصل. تُبث الآية عند الطلب وتُحفظ محلياً (ذاكرة مؤقتة حتى 150 MB).
- **الورد القرآني والمصحف الكامل:** مصحف المدينة (604 صفحات) بتصميم هادئ وإطار سورة مزخرف، حفظ تلقائي لموضع التوقف، متابعة الختمة، وتذكير يومي اختياري («وقت وردك القرآني») مع متابعة لطيفة لمرة واحدة إن لم يكتمل الورد.
- **الأذكار اليومية والتذكير:** 12 فئة من حصن المسلم مع عدّاد هادئ، سلسلة التزام، وتذكيرات محلية مستقلة لأذكار الصباح والمساء (معطّلة افتراضياً وتُتخطّى تلقائياً عند إتمامها).
- **صفحة «أخطائي»:** تجمع الكلمات التي تكرّر خطؤك فيها لتراجعها وتتدرّب عليها.

---

## حدود التطبيق (بكل صراحة)

- يتحقق «سمّع» من **الكلمات** و**احتمالات التشكيل** فقط — **ليس** حكماً على أحكام التجويد الدقيقة، ولا يغني عن المراجعة على شيخ أو معلم متقن.
- **الأرقام المقاسة حالياً (`v1.5.1`):**
  - اكتشاف الأخطاء المتعمدة (مجموعة B1): **8 / 8** (نسبة الأخطاء الفائتة الصامتة: **0 / 8 — 0.00%**).
  - الأخطاء الحمراء الوهمية على مجموعة الصوت العادي المحاكى (مع حساسية «هادئة» وقائمة رواية حفص): **0.00 / 100 كلمة** (وتنبيه كهرماني واحد بلا صوت).
  - *ملاحظة صادقة:* الاختبار على أصوات وهواتف عادية متنوعة ما زال مستمراً لتحسين الدقة باستمرار.

---

## الخصوصية

- **صوتك لا يغادر جهازك أبداً:** التسميع يعمل 100% على الجهاز دون إنترنت (يعمل في وضع الطيران).
- **بدون حسابات ولا تتبّع:** صفر تحليلات، صفر إعلانات، صفر حزم تقارير أعطال (لا Firebase ولا Sentry).
- **أذونات أندرويد ببساطة:**
  - **الميكروفون:** للتسميع ومعايرة مستوى الصوت فقط.
  - **الإشعارات والتنبيهات الدقيقة:** اختيارية تماماً لتذكيرات الأذكار والورد (معطّلة افتراضياً).
  - **الإنترنت:** يُستخدم فقط عند الاستماع الأول لآية من EveryAyah (ثم تُحفظ محلياً) أو فحص التحديثات من GitHub Releases.

---

## لقطات من التطبيق

| الشاشة الرئيسية | الورد القرآني (المصحف) |
| :---: | :---: |
| ![الشاشة الرئيسية](docs/screenshots/home-light.png) | ![الورد القرآني](docs/screenshots/quran-wird-light.png) |

| التسميع المباشر | الأذكار (حصن المسلم) |
| :---: | :---: |
| ![التسميع المباشر](docs/screenshots/live-mode-light.png) | ![الأذكار](docs/screenshots/adhkar-categories-light.png) |

---

## المصادر والتراخيص

- **النص القرآني:** مشروع [Tanzil](https://tanzil.net/) (النص العثماني).
- **الأذكار:** كتاب حصن المسلم.
- **محرك ونموذج التسميع الصوتي:** [Golden Quran Tasmee Engine](https://github.com/Golden-Quran/tasmee-engine) (النموذج غير معدّل ومرخّص بموجب **CC BY-SA 4.0**).
- **التلاوات الصوتية:** [EveryAyah](https://everyayah.com/) (بث وحفظ محلي عند الطلب).
- **الخط القرآني:** خط [Amiri Quran](https://www.amirifont.org/).
- **شفرة تطبيق سمّع:** رخصة [MIT](LICENSE).

---

## English Summary

**Tasmee3 (سمّع)** is an offline-first personal Quran memorization companion for Android and Desktop.

- **Download Android APK (36 MB, Android 8+):** [Tasmee3-Android.apk (latest)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk) — built-in in-app updates.
- **Download Windows:** [Tasmee3-Windows-x64.zip (latest)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Windows-x64.zip).
- **What it does:** Offline word-by-word live recitation checking (Golden Quran Tasmee Engine, CC BY-SA 4.0), natural pause/repeat & self-correction tolerance, «دي مش غلطة» false-alarm reporting, 16 verified EveryAyah reciters streamed & cached per ayah (zero bundled audio), full 604-page Mushaf wird & khatmah tracker, Hisn al-Muslim adhkar, and offline local reminders.
- **Privacy:** 100% on-device audio processing (works in airplane mode), zero accounts, zero analytics or crash SDKs.
- **Limits:** Checks words and possible diacritics only — not a tajweed judge and not a replacement for a qualified teacher.

---

### للمطوّرين (For Developers)

- [DECISIONS.md](DECISIONS.md) — القرارات المعمارية وتاريخ التطوير.
- [PROGRESS.md](PROGRESS.md) — سجل التقدم والاختبارات.
- [GitHub Releases](https://github.com/mobadawyx4/tasmee3-quran/releases) — جميع الإصدارات السابقة.

## Tafsir & English Meaning Attribution (QuranEnc)

Ayah tafsir and English meaning («المكتبة») are included with **written permission from Abdullah Radman (IslamHouse / QuranEnc.com)**:
- **Arabic Tafsir**: التفسير اليسير (`arabic_yaseer`, `v1.0.22`) — المصدر: [QuranEnc.com](https://quranenc.com)
- **English Meaning**: Rowwad Translation Center (`english_rwwad`, `v1.0.22`) — المصدر: [QuranEnc.com](https://quranenc.com)

> **License Notice**: QuranEnc tafsir and translation texts are **not** licensed under MIT; they remain subject to QuranEnc.com / IslamHouse terms and are displayed unchanged with attribution and footnotes. Texts are fetched at build time via `scripts/build_tafsir_db.py` (never committed to this public repository) and refreshed on each release.

## Desktop Update (One Command)

On Linux / macOS:
```bash
cd ~/tasmee3-quran && git pull --ff-only origin main && .venv/bin/pip install -q -e . && ./install.sh
```
Or click **«حدّث الآن»** in the in-app desktop update banner when a newer release is available.
