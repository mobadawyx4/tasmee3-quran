# سمّع — Tasmee3

**مصحف التسميع الشخصي — اقرأ من حفظك واحصل على تصحيح كلمة بكلمة على جهازك دون إنترنت. صوتك لا يغادر جهازك ولا يُرسل إلى أي خدمة خارجية.**

---

## التحميل والتثبيت

### أندرويد (موصى به — ~34.5 MiB، أندرويد 8+، 32-bit و64-bit)

**[تحميل Tasmee3-Android.apk (أحدث إصدار v1.8.1)](https://github.com/mobadawyx4/tasmee3-quran/releases/latest/download/Tasmee3-Android.apk)** · **[سياسة الخصوصية](PRIVACY_POLICY.md)** · **[دليل اختبار المستخدمين الحقيقيين](docs/REAL_USER_TEST_GUIDE.md)**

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
  - **اختبار صوت حقيقي (12 مقطعاً، 311 كلمة — قياس موثّق على Golden Quran Tasmee Engine):** الأخطاء الحمراء الوهمية **0 / 311 = 0.0 لكل 100 كلمة**، والمتوسط 99.83 (3 كلمات كهرمانية للمراجعة، و2 احتمال تشكيل بدون صوت) (المحرك القديم Whisper: 7 / 311 = 2.25 لكل 100 كلمة). الحد الأقصى لسلسلة الأخطاء الوهمية: 0.
  - **متانة الصوت (9 متغيرات، 201 كلمة: سرعة 1.35×، وقفات، ضوضاء بيضاء ووردية):** **0 / 201 = 0.0 لكل 100 كلمة** حمراء وهمية (كلمة كهرمانية واحدة بلا صوت).
  - **الأخطاء المتعمدة (مجموعة B1، 8 حالات، عبر مسار التسميع المباشر بشرائح 0.8 ثانية):** اكتُشف **7 / 8** (منها 6 / 6 أخطاء حذف أو استبدال؛ و1 / 2 من حالات الزيادة). متوسط طول سلسلة الأخطاء 2.5 كلمة، ومتوسط الكلمات المطلوبة لاستعادة التزامن 1.88. Whisper القديم: 7 / 8.
  - **زمن الاستجابة المباشر على الجهاز:** متوسط **22.5 مللي ثانية** لطلب شريحة 0.8 ثانية في آخر قياس محلي (أقصى p95 53.11 مللي ثانية)؛ Whisper القديم متوسطه 1264 مللي ثانية للمقطع.
  - *ملاحظة صادقة:* كشف الزيادة (كلمة زائدة لم تُقرأ) ما زال أضعف من المحرك القديم (حالة زيادة واحدة من اثنتين)، والاختبار على أصوات وهواتف عادية متنوعة مستمر. هذه أرقام مسار التسميع المحلي، وليست تقييماً للتجويد. أي أرقام «محاكاة» برمجية في سجلات التطوير القديمة ليست اختباراً صوتياً حقيقياً ولا تُستخدم هنا كدليل دقة.
  - في الوضع الهادئ (`calm`) لا تتحول الكلمة المنفردة المشكوك فيها وسط تلاوة صحيحة إلى خطأ أحمر أو صفارة؛ تظهر **كهرماني بلا صوت** للمراجعة. أما أخطاء الحذف أو الاستبدال المتجاورة/المتكررة فتبقى حمراء مع صفارة واحدة، وكذلك الحال في الوضعين العادي والمتشدد.
- **لماذا الوضع دون إنترنت هو الوحيد:** أُلغي الوضع عبر الإنترنت بالكامل ولم يعد للتطبيق أي مزود سحابي أو مفتاح API أو موافقة إرسال صوت. التسميع كله يتم بمحرك Golden Quran Tasmee Engine محلياً على الجهاز، ويعمل في وضع الطيران. القياس الكامل (نفس مجموعة الاختبار، 2026-12-31): `docs/eval/offline-live.json`؛ لإعادة التشغيل: `.venv/bin/python scripts/eval_offline_live.py`.
---

## الخصوصية

- **دون إنترنت دائماً:** التسميع والأذكار والورد تعمل 100% على الجهاز دون إنترنت (تعمل في وضع الطيران)، وصوتك لا يغادر جهازك ولا يُرسل إلى أي خدمة خارجية. لا يوجد وضع عبر الإنترنت ولا مفتاح API ولا موافقة إرسال صوت.
- **امسح كل بياناتي:** في الإعدادات زر **«امسح كل بياناتي»** يعرض حجم البيانات المحفوظة وتفاصيلها (جلسات، أخطاء، تسجيلات، تقارير «دي مش غلطة»، محفوظات)، ثم يطلب تأكيداً صريحاً قبل حذف السجل والأخطاء والتسجيلات والتقارير وتقدم الورد/الأذكار والمحفوظات نهائياً. لا يُحذف إلا بضغطك، وتُحفظ إعدادات التطبيق فقط (الوضع، التذكيرات، القارئ، معايرة الميكروفون). حفظ التسجيلات الصوتية **متوقف افتراضياً** (`save_recordings = false`).
- **بدون حسابات ولا تتبّع:** صفر تحليلات، صفر إعلانات، صفر حزم تقارير أعطال (لا Firebase ولا Sentry).
- **أذونات أندرويد ببساطة:**
  - **الميكروفون:** للتسميع ومعايرة مستوى الصوت فقط.
  - **الإشعارات والتنبيهات الدقيقة:** اختيارية تماماً لتذكيرات الأذكار والورد (معطّلة افتراضياً).
  - **الإنترنت:** يُستخدم فقط عند الاستماع الأول لآية من EveryAyah (ثم تُحفظ محلياً) أو فحص التحديثات من GitHub Releases. التسميع نفسه لا يستخدم الإنترنت إطلاقاً.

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
- **Privacy:** Tasmee is offline-only: all voice processing runs 100% on-device (works in airplane mode) and audio never leaves the device or reaches any external service. There is no online mode, API key, or consent flow. Zero accounts, zero analytics or crash SDKs. Settings includes **«امسح كل بياناتي»** showing storage size with explicit confirmation to erase history, mistakes, recordings, reports, progress and saved items while keeping app settings; saved recordings are OFF by default. Offline benchmark: `docs/eval/offline-live.json`; reproduce with `.venv/bin/python scripts/eval_offline_live.py`.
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
