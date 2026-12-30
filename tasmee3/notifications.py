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


def compute_notification_schedule(
    settings: Mapping[str, Any],
    *,
    morning_done_today: bool = False,
    evening_done_today: bool = False,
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

    return reminders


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
        if trigger_ms <= now_ms:
            if is_followup:
                continue
            days_behind = ((now_ms - trigger_ms) // day_ms) + 1
            trigger_ms += days_behind * day_ms
        updated = dict(item)
        updated["trigger_at_ms"] = trigger_ms
        rescheduled.append(updated)

    return rescheduled
