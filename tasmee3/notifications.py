"""Pure local notification scheduling logic for Adhkar and Quran Wird reminders.

All notifications are 100% offline, opt-in (off by default), and respect:
1. Completed-today skip: if today's morning/evening adhkar or daily Quran wird
   is already completed, today's reminder (and any follow-up) is skipped and
   scheduled for tomorrow instead.
2. Single gentle follow-up for Quran wird: if enabled and delay > 0, at most
   ONE follow-up is scheduled after the main wird reminder, and only when the
   wird has not been completed today. Never more than one follow-up per day.
3. Reboot / app-update reschedule: stored schedules can be recomputed cleanly
   against the current wall-clock time without firing stale past alarms.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any, Mapping

from tasmee3.prayer_times import calculate_prayer_times

ID_ADHKAR_MORNING = 1001
ID_ADHKAR_EVENING = 1002
ID_QURAN_WIRD = 1003
ID_QURAN_WIRD_FOLLOWUP = 1004
ID_TEST_NOTIFICATION = 1099

ACTION_ADHKAR_MORNING = "adhkar_morning"
ACTION_ADHKAR_EVENING = "adhkar_evening"
ACTION_QURAN_WIRD = "quran_wird"

ALLOWED_FOLLOWUP_DELAY_HOURS = (0, 1, 2, 3, 4, 6)
DEFAULT_FOLLOWUP_DELAY_HOURS = 3


@dataclass(frozen=True)
class ScheduledReminder:
    id: int
    key: str
    action: str
    title: str
    body: str
    trigger_at_ms: int
    trigger_iso: str
    is_followup: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_hhmm(value: str, fallback: str) -> tuple[int, int]:
    """Parse an HH:MM 24-hour string into (hour, minute), falling back safely."""
    raw = str(value or "").strip()
    parts = raw.split(":")
    if len(parts) == 2:
        try:
            h, m = int(parts[0]), int(parts[1])
            if 0 <= h <= 23 and 0 <= m <= 59:
                return h, m
        except ValueError:
            pass
    fh, fm = fallback.split(":")
    return int(fh), int(fm)


def _next_daily_trigger(now: datetime, hhmm: str, fallback: str, completed_today: bool) -> datetime:
    """Compute the next local trigger datetime for a daily reminder.

    If `completed_today` is True, always skip today and schedule for tomorrow.
    Otherwise, schedule for today if the time is still strictly in the future,
    or tomorrow if the time has already passed today.
    """
    hour, minute = parse_hhmm(hhmm, fallback)
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if completed_today or candidate <= now:
        candidate = candidate + timedelta(days=1)
    return candidate


def _dt_to_ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


_ARABIC_DIGITS_MAP = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def _to_arabic_digits(n: int) -> str:
    return str(n).translate(_ARABIC_DIGITS_MAP)


def compute_notification_schedule(
    settings: Mapping[str, Any],
    *,
    morning_done_today: bool = False,
    evening_done_today: bool = False,
    sleep_done_today: bool = False,
    wird_done_today: bool = False,
    now: datetime | None = None,
) -> list[ScheduledReminder]:
    """Return the exact list of upcoming local notifications to schedule."""
    current = now if now is not None else datetime.now().astimezone()
    reminders: list[ScheduledReminder] = []

    legacy_adhkar_on = bool(settings.get("adhkar_reminders_enabled", False))
    morning_on = bool(
        settings.get("adhkar_morning_reminder_enabled", legacy_adhkar_on)
    )
    evening_on = bool(
        settings.get("adhkar_evening_reminder_enabled", legacy_adhkar_on)
    )

    if morning_on:
        trigger = _next_daily_trigger(
            current,
            str(settings.get("adhkar_morning_time", "06:00")),
            "06:00",
            completed_today=morning_done_today,
        )
        reminders.append(
            ScheduledReminder(
                id=ID_ADHKAR_MORNING,
                key="adhkar_morning",
                action=ACTION_ADHKAR_MORNING,
                title="أذكار الصباح",
                body="صباح النور — حان وقت أذكار الصباح.",
                trigger_at_ms=_dt_to_ms(trigger),
                trigger_iso=trigger.isoformat(),
            )
        )

    if evening_on:
        trigger = _next_daily_trigger(
            current,
            str(settings.get("adhkar_evening_time", "17:00")),
            "17:00",
            completed_today=evening_done_today,
        )
        reminders.append(
            ScheduledReminder(
                id=ID_ADHKAR_EVENING,
                key="adhkar_evening",
                action=ACTION_ADHKAR_EVENING,
                title="أذكار المساء",
                body="مساء الخير — حان وقت أذكار المساء.",
                trigger_at_ms=_dt_to_ms(trigger),
                trigger_iso=trigger.isoformat(),
            )
        )

    if bool(settings.get("adhkar_sleep_reminder_enabled", False)):
        trigger = _next_daily_trigger(
            current,
            str(settings.get("adhkar_sleep_time", "22:30")),
            "22:30",
            completed_today=sleep_done_today,
        )
        reminders.append(
            ScheduledReminder(
                id=ID_ADHKAR_SLEEP,
                key="adhkar_sleep",
                action=ACTION_ADHKAR_SLEEP,
                title="أذكار النوم",
                body="قبل أن تنام — حصّن نفسك بأذكار النوم.",
                trigger_at_ms=_dt_to_ms(trigger),
                trigger_iso=trigger.isoformat(),
            )
        )

    if bool(settings.get("adhkar_after_prayer_reminder_enabled", False)):
        try:
            delay_min = max(0, min(60, int(settings.get("adhkar_after_prayer_delay_minutes", 15))))
        except (TypeError, ValueError):
            delay_min = 15
        city = str(settings.get("prayer_city", "cairo") or "cairo")
        method = str(settings.get("prayer_method", "egypt") or "egypt")
        prayer_labels = (
            ("fajr", "الفجر", 0),
            ("dhuhr", "الظهر", 1),
            ("asr", "العصر", 2),
            ("maghrib", "المغرب", 3),
            ("isha", "العشاء", 4),
        )
        today_pt = calculate_prayer_times(day=current.date(), city=city, method=method)["times"]
        tomorrow_date = (current + timedelta(days=1)).date()
        tomorrow_pt = calculate_prayer_times(day=tomorrow_date, city=city, method=method)["times"]
        for p_key, p_name_ar, idx in prayer_labels:
            ph, pm = parse_hhmm(today_pt[p_key], "12:00")
            cand = current.replace(hour=ph, minute=pm, second=0, microsecond=0) + timedelta(minutes=delay_min)
            if cand <= current:
                tph, tpm = parse_hhmm(tomorrow_pt[p_key], "12:00")
                cand = (current + timedelta(days=1)).replace(
                    hour=tph, minute=tpm, second=0, microsecond=0
                ) + timedelta(minutes=delay_min)
            reminders.append(
                ScheduledReminder(
                    id=ID_ADHKAR_AFTER_PRAYER_BASE + idx,
                    key=f"adhkar_after_prayer_{p_key}",
                    action=ACTION_ADHKAR_AFTER_PRAYER,
                    title=f"أذكار بعد صلاة {p_name_ar}",
                    body="لا تنسَ أذكار ما بعد السلام من الصلاة.",
                    trigger_at_ms=_dt_to_ms(cand),
                    trigger_iso=cand.isoformat(),
                )
            )

    wird_on = bool(settings.get("quran_reminder_enabled", False))
    if wird_on:
        wird_hhmm = str(settings.get("quran_reminder_time", "18:00"))
        wird_trigger = _next_daily_trigger(
            current,
            wird_hhmm,
            "18:00",
            completed_today=wird_done_today,
        )
        reminders.append(
            ScheduledReminder(
                id=ID_QURAN_WIRD,
                key="quran_wird",
                action=ACTION_QURAN_WIRD,
                title="وقت وردك القرآني",
                body="افتح مصحفك وأكمل وردك اليومي من حيث توقفت.",
                trigger_at_ms=_dt_to_ms(wird_trigger),
                trigger_iso=wird_trigger.isoformat(),
            )
        )

        followup_on = bool(settings.get("quran_followup_enabled", True))
        try:
            delay_hours = int(
                settings.get("quran_followup_delay_hours", DEFAULT_FOLLOWUP_DELAY_HOURS)
            )
        except (TypeError, ValueError):
            delay_hours = DEFAULT_FOLLOWUP_DELAY_HOURS
        if followup_on and delay_hours > 0:
            # Determine the base wird time for the single gentle follow-up:
            # - If wird is already done today, skip today's follow-up completely
            #   and schedule it after tomorrow's main wird reminder.
            # - If wird is NOT done today:
            #   - If today's main wird time hasn't passed yet, follow-up is today's wird + delay.
            #   - If today's main wird time already passed, but today's wird + delay is still
            #     in the future, schedule today's single follow-up!
            #   - If both passed, schedule after tomorrow's wird + delay.
            hour, minute = parse_hhmm(wird_hhmm, "18:00")
            today_wird = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
            today_followup = today_wird + timedelta(hours=delay_hours)

            if not wird_done_today and today_followup > current:
                followup_trigger = today_followup
            else:
                followup_trigger = wird_trigger + timedelta(hours=delay_hours)

            reminders.append(
                ScheduledReminder(
                    id=ID_QURAN_WIRD_FOLLOWUP,
                    key="quran_wird_followup",
                    action=ACTION_QURAN_WIRD,
                    title="تذكير لطيف بوردك القرآني",
                    body="لم يُسجَّل إتمام وردك اليوم بعد — دقائق قليلة تكفي.",
                    trigger_at_ms=_dt_to_ms(followup_trigger),
                    trigger_iso=followup_trigger.isoformat(),
                    is_followup=True,
                )
            )

    # Opt-in Fasting: White Days (Hijri 13, 14, 15 — evening before + morning of)
    if bool(settings.get("fasting_white_days_enabled", False)):
        eve_h, eve_m = parse_hhmm(str(settings.get("fasting_eve_time", "20:00")), "20:00")
        morn_h, morn_m = parse_hhmm(str(settings.get("fasting_morning_time", "05:30")), "05:30")
        for offset in range(0, 35):
            cand_date = (current + timedelta(days=offset)).date()
            _, _, h_day = gregorian_to_hijri(cand_date.year, cand_date.month, cand_date.day)
            if h_day in (13, 14, 15):
                eve_dt = current.replace(
                    year=cand_date.year, month=cand_date.month, day=cand_date.day,
                    hour=eve_h, minute=eve_m, second=0, microsecond=0,
                ) - timedelta(days=1)
                morn_dt = current.replace(
                    year=cand_date.year, month=cand_date.month, day=cand_date.day,
                    hour=morn_h, minute=morn_m, second=0, microsecond=0,
                )
                if eve_dt > current:
                    reminders.append(
                        ScheduledReminder(
                            id=ID_FASTING_WHITE_EVE,
                            key="fasting_white_eve",
                            action=ACTION_FASTING,
                            title="تذكير بصيام الأيام البيض",
                            body=f"غداً {h_day} هجرياً — من الأيام البيض، ذكّر نفسك بالنية.",
                            trigger_at_ms=_dt_to_ms(eve_dt),
                            trigger_iso=eve_dt.isoformat(),
                            is_followup=False,
                        )
                    )
                if morn_dt > current:
                    reminders.append(
                        ScheduledReminder(
                            id=ID_FASTING_WHITE_MORNING,
                            key="fasting_white_morning",
                            action=ACTION_FASTING,
                            title="اليوم من الأيام البيض",
                            body=f"اليوم {h_day} هجرياً — تقبّل الله صيامك.",
                            trigger_at_ms=_dt_to_ms(morn_dt),
                            trigger_iso=morn_dt.isoformat(),
                            is_followup=False,
                        )
                    )
                break

    # Opt-in Fasting: Monday & Thursday (day before: Sunday & Wednesday, default 18:00)
    if bool(settings.get("fasting_mon_thu_enabled", False)):
        raw_mon_thu_time = settings.get("fasting_mon_thu_time") or settings.get("fasting_eve_time", "18:00")
        eve_h, eve_m = parse_hhmm(str(raw_mon_thu_time), "18:00")
        for offset in range(0, 8):
            cand_date = (current + timedelta(days=offset)).date()
            # Python weekday: Monday=0, Thursday=3 (reminder fires day before: Sun=6, Wed=2)
            if cand_date.weekday() in (0, 3):
                eve_dt = current.replace(
                    year=cand_date.year, month=cand_date.month, day=cand_date.day,
                    hour=eve_h, minute=eve_m, second=0, microsecond=0,
                ) - timedelta(days=1)
                if eve_dt > current:
                    day_ar = "الاثنين" if cand_date.weekday() == 0 else "الخميس"
                    reminders.append(
                        ScheduledReminder(
                            id=ID_FASTING_MON_THU,
                            key="fasting_mon_thu",
                            action=ACTION_FASTING,
                            title=f"تذكير بصيام يوم {day_ar}",
                            body=f"غداً {day_ar} — صيام نافلة مبارك بإذن الله.",
                            trigger_at_ms=_dt_to_ms(eve_dt),
                            trigger_iso=eve_dt.isoformat(),
                            is_followup=False,
                        )
                    )
                    break

    # Opt-in Friday: Surah Al-Kahf reading reminder (Friday morning, default 09:00)
    if bool(settings.get("friday_kahf_enabled", False)):
        kh_h, kh_m = parse_hhmm(str(settings.get("friday_kahf_time", "09:00")), "09:00")
        for offset in range(0, 8):
            cand_date = (current + timedelta(days=offset)).date()
            if cand_date.weekday() == 4:  # Friday
                kh_dt = current.replace(
                    year=cand_date.year, month=cand_date.month, day=cand_date.day,
                    hour=kh_h, minute=kh_m, second=0, microsecond=0,
                )
                if kh_dt > current:
                    reminders.append(
                        ScheduledReminder(
                            id=ID_FRIDAY_KAHF,
                            key="friday_kahf",
                            action=ACTION_FRIDAY_KAHF,
                            title="قراءة سورة الكهف",
                            body="جمعة مباركة — لا تنسَ قراءة سورة الكهف نورٌ ما بين الجمعتين.",
                            trigger_at_ms=_dt_to_ms(kh_dt),
                            trigger_iso=kh_dt.isoformat(),
                            is_followup=False,
                        )
                    )
                    break

    # Opt-in Salawat on the Prophet (daily OR Friday only, adjustable count & time, no nagging repeats)
    if bool(settings.get("friday_salawat_enabled", False)):
        sl_h, sl_m = parse_hhmm(str(settings.get("friday_salawat_time", "14:00")), "14:00")
        schedule_mode = str(settings.get("salawat_schedule", "friday")).strip().lower()
        if schedule_mode not in ("daily", "friday"):
            schedule_mode = "friday"
        try:
            target_count = max(1, min(100000, int(settings.get("salawat_target_count", 100))))
        except (TypeError, ValueError):
            target_count = 100
        count_ar = _to_arabic_digits(target_count)
        salawat_title = "صلِّ على النبي ﷺ"
        salawat_body = f"صلِّ على النبي ﷺ — وردك اليوم {count_ar} مرة."

        if schedule_mode == "daily":
            sl_dt = _next_daily_trigger(
                current,
                f"{sl_h:02d}:{sl_m:02d}",
                "14:00",
                completed_today=False,
            )
            reminders.append(
                ScheduledReminder(
                    id=ID_FRIDAY_SALAWAT,
                    key="salawat_daily",
                    action=ACTION_FRIDAY_SALAWAT,
                    title=salawat_title,
                    body=salawat_body,
                    trigger_at_ms=_dt_to_ms(sl_dt),
                    trigger_iso=sl_dt.isoformat(),
                    is_followup=False,
                )
            )
        else:
            for offset in range(0, 8):
                cand_date = (current + timedelta(days=offset)).date()
                if cand_date.weekday() == 4:  # Friday
                    sl_dt = current.replace(
                        year=cand_date.year, month=cand_date.month, day=cand_date.day,
                        hour=sl_h, minute=sl_m, second=0, microsecond=0,
                    )
                    if sl_dt > current:
                        reminders.append(
                            ScheduledReminder(
                                id=ID_FRIDAY_SALAWAT,
                                key="friday_salawat",
                                action=ACTION_FRIDAY_SALAWAT,
                                title=salawat_title,
                                body=salawat_body,
                                trigger_at_ms=_dt_to_ms(sl_dt),
                                trigger_iso=sl_dt.isoformat(),
                                is_followup=False,
                            )
                        )
                        break

    return reminders


ID_FASTING_WHITE_EVE = 1105
ID_FASTING_WHITE_MORNING = 1106
ID_FASTING_MON_THU = 1107
ID_FRIDAY_KAHF = 1108
ID_FRIDAY_SALAWAT = 1109
ID_ADHKAR_SLEEP = 1110
ID_ADHKAR_AFTER_PRAYER_BASE = 1120
ACTION_FASTING = "fasting"
ACTION_FRIDAY_KAHF = "friday_kahf"
ACTION_FRIDAY_SALAWAT = "friday_salawat"
ACTION_ADHKAR_SLEEP = "adhkar_sleep"
ACTION_ADHKAR_AFTER_PRAYER = "adhkar_after_prayer"


def gregorian_to_hijri(year: int, month: int, day: int) -> tuple[int, int, int]:
    """Convert Gregorian (Y, M, D) to tabular Islamic Hijri (H_year, H_month, H_day) offline."""
    # Fliegel-Van Flandern Julian Day Number
    a = (14 - month) // 12
    y = year + 4800 - a
    m = month + 12 * a - 3
    jdn = day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    # Tabular Islamic calendar conversion
    l = jdn - 1948440 + 10632
    n = (l - 1) // 10631
    l = l - 10631 * n + 354
    j = ((10985 - l) // 5316) * ((50 * l) // 17719) + (l // 5670) * ((43 * l) // 15238)
    l = l - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
    h_month = (24 * l) // 709
    h_day = l - (709 * h_month) // 24
    h_year = 30 * n + j - 30
    return int(h_year), int(h_month), int(h_day)


def reschedule_after_reboot(
    stored_reminders: list[Mapping[str, Any]],
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Recompute valid future triggers from stored reminders after device reboot.

    - Any reminder whose trigger is still in the future is kept as-is.
    - Any non-followup daily reminder whose trigger passed while the device was
      powered off is rolled forward by whole days until strictly in the future
      (never firing a stale burst immediately on boot).
    - Any follow-up whose trigger passed while powered off is dropped (never
      nagging after the fact).
    """
    current = now if now is not None else datetime.now().astimezone()
    now_ms = _dt_to_ms(current)
    day_ms = 24 * 60 * 60 * 1000
    rescheduled: list[dict[str, Any]] = []

    for item in stored_reminders:
        trigger_ms = int(item.get("trigger_at_ms", 0))
        is_followup = bool(item.get("is_followup", False))
        key = str(item.get("key") or "")
        if trigger_ms <= now_ms:
            if is_followup:
                continue
            if key in ("friday_kahf", "friday_salawat"):
                week_ms = 7 * day_ms
                weeks_behind = ((now_ms - trigger_ms) // week_ms) + 1
                trigger_ms += weeks_behind * week_ms
            elif key == "fasting_mon_thu":
                # Roll forward to the next Sunday (6) or Wednesday (2)
                dt = datetime.fromtimestamp(trigger_ms / 1000.0, tz=current.tzinfo)
                while _dt_to_ms(dt) <= now_ms or dt.weekday() not in (2, 6):
                    dt = dt + timedelta(days=1)
                trigger_ms = _dt_to_ms(dt)
            else:
                days_behind = ((now_ms - trigger_ms) // day_ms) + 1
                trigger_ms += days_behind * day_ms
        updated = dict(item)
        updated["trigger_at_ms"] = trigger_ms
        rescheduled.append(updated)

    return rescheduled
