# سمّع — Tasmee3

**مصحف التسميع الشخصي — اقرأ من حفظك واحصل على تصحيح كلمة بكلمة دون إنترنت.**

---

## التحميل والتثبيت

### أندرويد (موصى به — 36.5 MiB تقريباً، أندرويد 8+، 32-bit و64-bit)

**[تحميل Tasmee3-Android.apk (أحدث إصدار v1.6.0)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk)**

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
- **الورد القرآني والمصحف الكامل:** مصحف المدينة (604 صفحات) بتصميم هادئ وإطار سورة مزخرف، حفظ تلقائي لموضع التوقف، متابعة الختمة، وتذكير يومي اختياري («وقت وردك القرآني») مع متابعة لطيفة لمرة واحدة إن لم يكتمل الورد. الضغط على أي آية يفتح إجراءاتها: حفظ الموضع، تلاوة الآية، تشغيل من هنا، تكرار ×٣، تسميع هذه الآية، ملاحظة، إضافة إلى «المحفوظة»، ومشاركة. وزر «المحفوظة» في شريط المصحف يعرض الآيات المحفوظة والملاحظات.
- **الأذكار اليومية والتذكير:** 12 فئة من حصن المسلم مع عدّاد هادئ، سلسلة التزام، وتذكيرات محلية مستقلة لأذكار الصباح والمساء والورد القرآني (معطّلة افتراضياً وتُتخطّى تلقائياً عند إتمامها). تستخدم التذكيرات `AlarmClock` عند توفر الإذن الدقيق مع بديل احتياطي، وتُعاد جدولتها بعد إعادة التشغيل أو تحديث التطبيق، وتفتح الشاشة الصحيحة عند الضغط. في الإعدادات شاشة **«صحة التذكيرات»** توضح حالة الإشعارات والتنبيه الدقيق واستثناء البطارية وتقييد الشركة المصنّعة (Xiaomi/Oppo/Vivo) مع زر إصلاح لكل صف وزر **«جرّب التذكير بعد دقيقة»**.
- **صفحة «سجلي»:** تجمع جلساتك السابقة (للمراجعة) وقائمة أخطائك المتكرّرة مع تدريب مباشر عليها.

---

## حدود التطبيق (بكل صراحة)

- يتحقق «سمّع» من **الكلمات** و**احتمالات التشكيل** فقط — **ليس** حكماً على أحكام التجويد الدقيقة، ولا يغني عن المراجعة على شيخ أو معلم متقن.
- **الأرقام المقاسة حالياً (`v1.6.0`):**
  - **اختبار صوت حقيقي (12 مقطعاً، 311 كلمة — قياس موثّق على Golden Quran Tasmee Engine):** الأخطاء الحمراء الوهمية **3 / 311 = 0.96 لكل 100 كلمة** (المحرك القديم Whisper: 7 / 311 = 2.25 لكل 100 كلمة).
  - **الأخطاء المتعمدة (مجموعة B1، 8 حالات):** اكتُشف **5 / 8** (منها 5 / 6 أخطاء حذف أو استبدال؛ ولم تُكتشف حالتا الزيادة 0 / 2). Whisper القديم: 7 / 8.
  - **زمن الاستجابة المباشر على الجهاز:** متوسط **2.72 مللي ثانية** لكل مقطع (Whisper: 1264 مللي ثانية) في قياس المعالجة المحلية.
  - *ملاحظة صادقة:* كشف الزيادة (كلمة زائدة لم تُقرأ) ما زال أضعف من المحرك القديم، والاختبار على أصوات وهواتف عادية متنوعة مستمر. هذه أرقام محرك التسميع المحلي، وليست تقييماً للتجويد. أي أرقام «محاكاة» برمجية في سجلات التطوير القديمة ليست اختباراً صوتياً حقيقياً ولا تُستخدم هنا كدليل دقة.
  - في الوضع الهادئ (`calm`) عتبة التأكيد الأحمر 0.75، والخطأ غير المؤكد يظهر كهرماني بلا صوت حتى يتأكد في مقطعين متتاليين، ثم يتحول للأحمر مع صفارة واحدة فقط.
- **التسميع عبر الإنترنت — لم يُشحن في v1.6.0:** أُبقي التسميع المحلي فقط لأنه لا يتوفر مزوّد تعرّف صوتي مسموح/مجاني يمكن الاعتماد عليه لقياس الدقة بصدق دون تضمين مفاتيح سرية. لا يوجد مفتاح API في التطبيق أو المستودع، ولا يُرسل الصوت لأي خدمة. إعادة التقييم تحتاج مفتاحاً مجانياً موثقاً أو مفتاح المستخدم مع موافقة عربية صريحة، ثم قياس نفس المجموعة (أخطاء وهمية، تتابع، إعادة مزامنة، أخطاء متعمدة، زمن استجابة) قبل أي شحن.

---

## الخصوصية

- **صوتك لا يغادر جهازك أبداً:** التسميع يعمل 100% على الجهاز دون إنترنت (يعمل في وضع الطيران).
- **امسح كل بياناتي:** في الإعدادات زر **«امسح كل بياناتي»** يعرض حجم البيانات المحفوظة وتفاصيلها (جلسات، أخطاء، تسجيلات، تقارير «دي مش غلطة»، محفوظات)، ثم يطلب تأكيداً صريحاً قبل حذف السجل والأخطاء والتسجيلات والتقارير وتقدم الورد/الأذكار والمحفوظات نهائياً. لا يُحذف إلا بضغطك، وتُحفظ إعدادات التطبيق فقط (الوضع، التذكيرات، القارئ، معايرة الميكروفون). حفظ التسجيلات الصوتية **متوقف افتراضياً** (`save_recordings = false`).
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

- **Download Android APK (v1.6.0, ~36.5 MiB, Android 8+, 32-bit & 64-bit):** [Tasmee3-Android.apk (latest)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk) — built-in in-app updates.
- **Download Windows:** [Tasmee3-Windows-x64.zip (latest)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Windows-x64.zip).
- **What it does:** Offline word-by-word live recitation checking (Golden Quran Tasmee Engine, CC BY-SA 4.0), natural pause/repeat & self-correction tolerance, «دي مش غلطة» false-alarm reporting, 16 verified EveryAyah reciters streamed & cached per ayah (zero bundled audio), full 604-page Mushaf wird & khatmah tracker, Hisn al-Muslim adhkar, and offline local reminders.
- **Privacy:** 100% on-device audio processing (works in airplane mode), zero accounts, zero analytics or crash SDKs. Settings includes **«امسح كل بياناتي»** showing storage size with explicit confirmation to erase history, mistakes, recordings, reports, progress and saved items while keeping app settings; saved recordings are OFF by default. Online tasmee is not shipped in v1.6.0 (no ASR provider key or free endpoint was available to measure it honestly), so voice never leaves the device.
- **Limits:** Checks words and possible diacritics only — not a tajweed judge and not a replacement for a qualified teacher.

---

### للمطوّرين (For Developers)

- [DECISIONS.md](DECISIONS.md) — القرارات المعمارية وتاريخ التطوير.
- [PROGRESS.md](PROGRESS.md) — سجل التقدم والاختبارات.
- [GitHub Releases](https://github.com/mobadawyx4/tasmee3-quran/releases) — جميع الإصدارات السابقة.

## Tafsir & English Meaning (QuranEnc) — temporarily hidden

In **v1.6.0** the tafsir/«المكتبة» UI is hidden and its read endpoint is cleanly disabled (`TAFSIR_UI_ENABLED = False`). The store and data path remain in the codebase in a disabled state, and the QuranEnc database is excluded from the Android bundle. The library will return in a later release after the remaining review/fixes.

Earlier v1.5.8 builds included the following texts with **written permission from Abdullah Radman (IslamHouse / QuranEnc.com)**, and this attribution is preserved:
- **Arabic Tafsir**: التفسير اليسير (`arabic_yaseer`, `v1.0.22`) — المصدر: [QuranEnc.com](https://quranenc.com)
- **English Meaning**: Rowwad Translation Center (`english_rwwad`, `v1.0.22`) — المصدر: [QuranEnc.com](https://quranenc.com)

> **License Notice**: QuranEnc tafsir and translation texts are **not** licensed under MIT; they remain subject to QuranEnc.com / IslamHouse terms. Any future re-enabling must display them unchanged with attribution and footnotes. Texts are fetched at build time via `scripts/build_tafsir_db.py` (never committed to this public repository).

## Desktop Update (One Command)

On Linux / macOS:
```bash
cd ~/tasmee3-quran && git pull --ff-only origin main && .venv/bin/pip install -q -e . && ./install.sh
```
Or click **«حدّث الآن»** in the in-app desktop update banner when a newer release is available.
