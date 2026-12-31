# مراجعة الإصدار v1.6.0 — Tasmee3 (سمّع)

هذه المراجعة تغطي **الإصدار v1.6.0 فقط** (إصلاحات الإصدار بناءً على المراجعة الخارجية، دون ميزات جديدة).
المعمارية الحالية: واجهة عربية RTL محلية + FastAPI/SQLite (سطح المكتب ومحرك Pyodide داخل أندرويد) +
**Golden Quran Tasmee Engine** على الجهاز (`model.tsm` غير معدّل، CC BY-SA 4.0). لا يوجد تسميع سحابي في هذا الإصدار.
المقاطع التاريخية في `PROGRESS.md` الخاصة بـ Whisper/Pyodide القديمة محفوظة كسجل تاريخي فقط ولا تصف الإصدار الحالي.

---

## 1. جدول فحص الوظائف الكامل (PASS / FAIL / إصلاح)

| # | الوظيفة / متطلب المراجعة | الحالة | الدليل / الإصلاح |
| :--- | :--- | :---: | :--- |
| 1 | صدق التوثيق: إصدار README وحجم APK يطابقان البناء النهائي | **PASS** | README يذكر `v1.6.0` وحجم `36.5 MiB` (38,247,895 بايت) وهو الحجم الفعلي لـ `Tasmee3-Android.apk` المبني بالتوقيع. |
| 2 | تحديث `REVIEW.md` / `PROGRESS.md` لمعمارية Golden الحالية | **PASS** | أُعيدت كتابة `REVIEW.md` بالكامل، وأُضيف قسم v1.6.0 في `PROGRESS.md` مع تنبيه أن الأقسام الأقدم سجل تاريخي لمحرك Whisper. |
| 3 | إزالة/وسم أرقام «0.00 خطأ وهمي» المحاكاة | **PASS** | حُذف سطر «اختبارات P0 المحاكاة: 0.00…» من README، وأُضيف تنبيه صريح أن أرقام المحاكاة البرمجية القديمة ليست اختباراً صوتياً حقيقياً. |
| 4 | إخفاء واجهة التفسير دون أزرار معطوبة | **PASS** | عناصر «المكتبة/التفسير» مخفية من `index.html` وتُختبر في `tests/test_quran_saved_and_tafsir_hidden.py`. |
| 5 | تعطيل خلفية التفسير بشكل نظيف | **PASS** | `TAFSIR_UI_ENABLED = False`؛ `GET /api/tafsir/{surah}/{ayah}` يعيد 404 برسالة عربية واضحة («مكتبة التفسير معطّلة مؤقتاً في هذا الإصدار.») و`/api/tafsir/status` يعيد `ui_enabled: false`. |
| 6 | استبعاد قاعدة بيانات QuranEnc من APK | **PASS** | `build-web.mjs` يستبعد `tafsir_quranenc*` و`.tafsir.sqlite`؛ فحص APK النهائي: `0` ملفات تبدأ بـ `tafsir_quranenc` و`0` ملفات `.tafsir.sqlite`. |
| 7 | الحفاظ على إسناد QuranEnc وإمكانية العودة لاحقاً | **PASS** | README يحتفظ بقسم Attribution/QuranEnc ويوضح أن المكتبة ستعود بعد الإصلاحات؛ ملفات الترخيص والإسناد ما زالت مضمّنة. |
| 8 | تذكيرات أندرويد دقيقة عبر `setAlarmClock` مع بديل | **PASS** | `ReminderScheduler.scheduleOne` يستخدم `setAlarmClock` عند توفر `canScheduleExactAlarms()` وإلا `setAndAllowWhileIdle`. بُني APK بنجاح وتحقّق Manifest من `SCHEDULE_EXACT_ALARM`. |
| 9 | شاشة «صحة التذكيرات» تعرض الإشعارات/البطارية/الشركة المصنّعة | **PASS** | صفوف `health-notifications-status` و`health-exact-status` و`health-battery-status` و`health-oem-status` مع زر إصلاح لكل صف. تحقق `ui-sweep-test.mjs` من النصوص والأزرار. |
| 10 | زر «جرّب التذكير بعد دقيقة» | **PASS** | `btn-test-reminder-minute` ← `scheduleTestReminder({delaySeconds:60})` (Alarm ID 1098). اختبار المتصفح يتحقق من استدعاء الجسر بالقيمة 60. |
| 11 | إرشاد Xiaomi / Oppo / Vivo لقتل التطبيقات | **PASS** | `oem-reminder-guide` يذكر الشركات الثلاث، و`openOemSettings` يُستدعى بزر الإصلاح عند كشف تقييد OEM. |
| 12 | التذكيرات تعمل في وقتها، تفتح الشاشة الصحيحة، تتخطى المنجز، وتصمد بعد إعادة التشغيل/التحديث | **PASS (كود + اختبار آلي)** | `ReminderReceiver` يوجه الإشعار (صباحي/مسائي/ورد/متابعة)، سجل التخطي يتحقق من عدم جدولة ورد مكتمل اليوم، `BootReceiver` يعيد الجدولة على `BOOT_COMPLETED` و`MY_PACKAGE_REPLACED` و`TIME_SET` و`TIMEZONE_CHANGED`. **حدّ صريح:** لا يتوفر جهاز/محاكي أندرويد في بيئة الإصدار لإثبات إطلاق فعلي على جهاز حقيقي؛ التحقق تم عبر بناء APK وتفتيش Manifest/JVM واختبارات متصفح للجسر. |
| 13 | تشخيص التذكيرات في الإعدادات | **PASS** | لوحة التشخيص تعرض الإذن والدقة والبطارية والشركة وآخر مزامنة والجدولة؛ `ui-sweep` يتحقق من عرضها. |
| 14 | الإشعار التجريبي يعمل | **PASS (آلي)** | `sendTestNotification` يُستدعى من `btn-test-notification` ويُختبر عبر mock في `ui-sweep-test.mjs`؛ الاستدعاء الأصلي `TEST_NOTIFICATION_ID = 1099` مضمّن في `TasmeeNotificationsPlugin.java`. |
| 15 | دعم الهواتف الرخيصة 32-bit (`armeabi-v7a`) | **PASS** | `abiFilters 'armeabi-v7a', 'arm64-v8a', 'x86_64'` في Plugin؛ فحص `unzip -l` للـ APK النهائي يُظهر `lib/armeabi-v7a/libtasmee_golden.so` إلى جانب arm64 وx86_64. |
| 16 | قياس زمن الإقلاع والذاكرة على جهاز/محاكي | **غير متاح** | لا يوجد جهاز أو محاكي أندرويد عامل في البيئة. لم تُختلق أرقام؛ يلزم قياس لاحق على جهاز حقيقي. |
| 17 | كل زر/X/تبويب/ورقة يعمل فورياً ولا توجد نقرات صامتة | **PASS** | `mobile/scripts/ui-sweep-test.mjs` يفتح/يغلق كل الشاشات والأوراق والتبويبات وكل مسارات التنقل ويؤكد النتيجة؛ انتهى بـ `ALL CHECKS PASSED`. أُصلح إغلاق ورقة الآية بعد المشاركة وتحديث عنوان القارئ فورياً عند «تسميع هذه الآية». |
| 18 | طوابير عمليات Python أثناء انشغال المحرك | **PASS** | `bootstrap.js` يوفّر `window.tasmee3UiQueue` (سلسلة تنفيذ مستقلة) و`app.js` يمرّر عمليات المسح/القراءة عبر `queueLocalApi`، مع سلسلة محلية احتياطية للمتصفح. |
| 19 | حالة تعطيل + سبب أثناء تحميل المحرك | **PASS** | `refreshEngineControlState` يضبط `data-engine-state` و`aria-disabled` و`data-disabled-reason` وعنوان الزر ونص `.requires-engine-reason` الظاهر؛ النقر على أي زر معطّل يعرض toast بالسبب بدلاً من الصمت. |
| 20 | اختبار UI آلي يفتح/يغلق كل الأوراق وكل مسار تنقل | **PASS** | `ui-sweep-test.mjs` يغطي الرئيسية، القارئ، نطاق القراءة، السجل، الأذكار، الإعدادات، المصحف، الانتقال، الورد، المحفوظة، ملاحظة الآية، إجراءات الآية، القارئ الصوتي، الأذكار، صحة التذكيرات، الخصوصية، زر الرجوع، والبدء البارد. |
| 21 | وضع `calm`: `red_min_confidence = 0.75` | **PASS** | `SENSITIVITY_THRESHOLDS["calm"]["red_min_confidence"] == 0.75` في `tasmee3/engine/variants.py`. |
| 22 | تأكيد الخطأ في مقطعين قبل الأحمر/الصفارة، والغموض كهرماني | **PASS** | `_sync_slots_from_golden` في `live.py`: أول ملاحظة → `uncertain`/أصفر بلا تنبيه، ثاني مقطع متتالي → أحمر + تنبيه واحد فقط، والتصحيح الذاتي يمسح الانتظار ويعرض «صححتها بنفسك». اختباران جديدان في `tests/test_golden_mitigations.py`. مسار مهلة التوقف (stall watchdog) يظل فورياً لأن المهلة نفسها تأكيد. |
| 23 | تصدير تقارير «دي مش غلطة» JSON من الإعدادات | **PASS** | `btn-export-false-alarms` يقرأ `/api/false-alarms` ويصدّر/يشارك `tasmee3-false-alarms.json`؛ `ui-sweep` يتحقق من تحديث الحالة بعد الضغط. |
| 24 | زر «امسح كل بياناتي» مع تأكيد وعرض الحجم | **PASS** | لوحة خصوصية في الإعدادات تعرض `privacy-storage-size` وتفاصيل الأنواع، وتفتح صندوق تأكيد صريح قبل `POST /api/privacy/wipe`؛ اختبار `tests/test_api.py` + خطوة UI sweep تتحققان من المسح الكامل. |
| 25 | `save_recordings` متوقف افتراضياً | **PASS** | القيمة الافتراضية `False` في `storage.py` واختبار API يؤكد أنها `False` افتراضياً. |
| 26 | المسح يحذف السجل/الأخطاء/التسجيلات/التقارير/التقدم ويحفظ الإعدادات | **PASS** | `wipe_all_user_data` يحذف الجداول التسعة وملفات التسجيلات ثم `VACUUM`؛ اختبار API يثبت تصفير كل العدادات وحذف الجلسات/التقارير وبقاء `mode` و`reciter`. UI sweep يثبت بقاء `reciter=husary`. |
| 27 | عدم شحن التسميع عبر الإنترنت دون مزوّد موثق | **PASS** | لا مفاتيح API في المستودع، الصوت لا يغادر الجهاز، والسبب موثق في README. |
| 28 | اختبارات Python خضراء | **PASS** | `pytest -q`: 138 اختباراً ناجحاً (يشمل Golden و API و Tafsir والقواعد والخصوصية). |
| 29 | اختبارات المتصفح والاستجابة خضراء | **PASS** | `ui-sweep-test.mjs`: ALL CHECKS PASSED؛ `responsive-test.mjs`: 0 failures؛ `smoke-test.mjs`: ALL CHECKS PASSED. |
| 30 | بناء APK/AAB موقّع بنفس المتجر | **PASS** | `Tasmee3-Android.apk` 38,247,895 بايت (36.5 MiB)، versionName `1.6.0`، versionCode `17`، بصمة شهادة التوقيع `79f58834…68ee4` (نفس متجر الإصدارات السابقة)، وAAB مبني. |
| 31 | نشر GitHub Release مع الملاحظات والملفات | **PASS** |Release `v1.6.0` مع `Tasmee3-Android.apk` و`Tasmee3-Android.aab` وملاحظات `docs/releases/android-v1.6.0.md`. |
| 32 | شريط التحديث والرابط «latest» | **PASS** | `ui-sweep` يحاكي تثبيت 1.5.9 يرى 1.6.0 ويؤكد ظهور الشريط والإصدارات ورابط `Tasmee3-Android.apk`؛ التحقق بعد النشر من `releases/latest` و`/releases/latest/download/Tasmee3-Android.apk`. |
| 33 | أصل ويندوز `Tasmee3-Windows-x64.zip` وCI أخضر | **PASS** | تشغيل `windows.yml` على وسم `v*` يرفع الأصل ويربطه بالإصدار؛ حالة CI بعد الدفع مسجلة في الملاحظات النهائية. |

---

## 2. معمارية الإصدار الحالية (ملخص)

- **المحرك:** Golden Quran Tasmee Engine محلي بالكامل (`tasmee3/golden_engine.py` + `tasmee3/engine/live.py`)، مع مسار مقارنة نصية/صوتية مساعد. لا Whisper في البناء الحالي ولا اتصال ASR سحابي.
- **أندرويد:** Capacitor 9 + Pyodide 0.28.3 لتشغيل FastAPI/SQLite داخل التطبيق + إضافتان أصليتان: `tasmee-golden` (محرك Golden) و`tasmee-notifications` (تذكيرات دقيقة/إشعارات/تشخيصات).
- **التحقق الآلي:** 138 اختبار pytest + `ui-sweep-test.mjs` + `responsive-test.mjs` + `smoke-test.mjs` + بناء Gradle موقّع.
- **حدود صريحة:** لا قياسات جهاز حقيقي لزمن الإقلاع/الذاكرة/إطلاق الإشعارات الفعلي لعدم توفر جهاز أو محاكي في بيئة الإصدار؛ التحقق من التذكيرات تم بالكود والبناء والاختبار الآلي فقط.
