"""Unit tests for offline local notification scheduling and settings persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from tasmee3.notifications import (
    ACTION_ADHKAR_EVENING,
    ACTION_ADHKAR_MORNING,
    ACTION_QURAN_WIRD,
    ID_ADHKAR_EVENING,
    ID_ADHKAR_MORNING,
    ID_QURAN_WIRD,
    ID_QURAN_WIRD_FOLLOWUP,
    compute_notification_schedule,
    reschedule_after_reboot,
)
from tasmee3.storage import DEFAULT_SETTINGS, LocalStorage


def _dt(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def test_all_notifications_off_by_default():
    reminders = compute_notification_schedule(DEFAULT_SETTINGS, now=_dt(2026, 5, 10, 5, 0))
    assert reminders == []


def test_morning_and_evening_adhkar_independent_toggles():
    settings = {
        **DEFAULT_SETTINGS,
        "adhkar_morning_reminder_enabled": True,
        "adhkar_morning_time": "06:30",
        "adhkar_evening_reminder_enabled": False,
        "adhkar_evening_time": "17:15",
    }
    now = _dt(2026, 5, 10, 5, 0)
    reminders = compute_notification_schedule(settings, now=now)
    assert len(reminders) == 1
    assert reminders[0].id == ID_ADHKAR_MORNING
    assert reminders[0].action == ACTION_ADHKAR_MORNING
    assert reminders[0].trigger_iso.startswith("2026-05-10T06:30:00")


def test_completed_today_skips_adhkar_until_tomorrow():
    settings = {
        **DEFAULT_SETTINGS,
        "adhkar_morning_reminder_enabled": True,
        "adhkar_morning_time": "06:00",
        "adhkar_evening_reminder_enabled": True,
        "adhkar_evening_time": "17:00",
    }
    now = _dt(2026, 5, 10, 5, 30)
    reminders = compute_notification_schedule(
        settings,
        morning_done_today=True,
        evening_done_today=False,
        now=now,
    )
    by_id = {r.id: r for r in reminders}
    # Morning already done today -> scheduled for tomorrow
    assert by_id[ID_ADHKAR_MORNING].trigger_iso.startswith("2026-05-11T06:00:00")
    # Evening not done yet -> scheduled for today
    assert by_id[ID_ADHKAR_EVENING].trigger_iso.startswith("2026-05-10T17:00:00")
    assert by_id[ID_ADHKAR_EVENING].action == ACTION_ADHKAR_EVENING


def test_quran_wird_and_single_gentle_followup_when_incomplete():
    settings = {
        **DEFAULT_SETTINGS,
        "quran_reminder_enabled": True,
        "quran_reminder_time": "18:00",
        "quran_followup_enabled": True,
        "quran_followup_delay_hours": 3,
    }
    now = _dt(2026, 5, 10, 12, 0)
    reminders = compute_notification_schedule(settings, wird_done_today=False, now=now)
    by_id = {r.id: r for r in reminders}
    assert set(by_id.keys()) == {ID_QURAN_WIRD, ID_QURAN_WIRD_FOLLOWUP}
    assert by_id[ID_QURAN_WIRD].title == "وقت وردك القرآني"
    assert by_id[ID_QURAN_WIRD].action == ACTION_QURAN_WIRD
    assert by_id[ID_QURAN_WIRD].trigger_iso.startswith("2026-05-10T18:00:00")
    # Exactly ONE follow-up, 3 hours later (21:00)
    assert by_id[ID_QURAN_WIRD_FOLLOWUP].is_followup is True
    assert by_id[ID_QURAN_WIRD_FOLLOWUP].trigger_iso.startswith("2026-05-10T21:00:00")
    assert sum(1 for r in reminders if r.is_followup) == 1


def test_quran_wird_completed_today_skips_main_and_followup():
    settings = {
        **DEFAULT_SETTINGS,
        "quran_reminder_enabled": True,
        "quran_reminder_time": "18:00",
        "quran_followup_enabled": True,
        "quran_followup_delay_hours": 3,
    }
    now = _dt(2026, 5, 10, 12, 0)
    reminders = compute_notification_schedule(settings, wird_done_today=True, now=now)
    by_id = {r.id: r for r in reminders}
    # Both main and follow-up pushed to tomorrow
    assert by_id[ID_QURAN_WIRD].trigger_iso.startswith("2026-05-11T18:00:00")
    assert by_id[ID_QURAN_WIRD_FOLLOWUP].trigger_iso.startswith("2026-05-11T21:00:00")


def test_quran_followup_can_be_disabled():
    settings = {
        **DEFAULT_SETTINGS,
        "quran_reminder_enabled": True,
        "quran_reminder_time": "18:00",
        "quran_followup_enabled": False,
        "quran_followup_delay_hours": 0,
    }
    reminders = compute_notification_schedule(settings, wird_done_today=False, now=_dt(2026, 5, 10, 12, 0))
    assert [r.id for r in reminders] == [ID_QURAN_WIRD]


def test_quran_followup_still_fires_today_after_main_time_passed_if_incomplete():
    settings = {
        **DEFAULT_SETTINGS,
        "quran_reminder_enabled": True,
        "quran_reminder_time": "18:00",
        "quran_followup_enabled": True,
        "quran_followup_delay_hours": 3,
    }
    # 19:00: main 18:00 already passed, wird still incomplete -> follow-up at 21:00 today!
    reminders = compute_notification_schedule(settings, wird_done_today=False, now=_dt(2026, 5, 10, 19, 0))
    by_id = {r.id: r for r in reminders}
    assert by_id[ID_QURAN_WIRD].trigger_iso.startswith("2026-05-11T18:00:00")
    assert by_id[ID_QURAN_WIRD_FOLLOWUP].trigger_iso.startswith("2026-05-10T21:00:00")


def test_reboot_reschedule_rolls_forward_daily_and_drops_stale_followup():
    settings = {
        **DEFAULT_SETTINGS,
        "adhkar_morning_reminder_enabled": True,
        "adhkar_morning_time": "06:00",
        "quran_reminder_enabled": True,
        "quran_reminder_time": "18:00",
        "quran_followup_enabled": True,
        "quran_followup_delay_hours": 3,
    }
    initial = compute_notification_schedule(settings, now=_dt(2026, 5, 10, 5, 0))
    stored = [r.to_dict() for r in initial]

    # Device was powered off until 22:00 on the same day
    after_reboot = reschedule_after_reboot(stored, now=_dt(2026, 5, 10, 22, 0))
    by_id = {r["id"]: r for r in after_reboot}

    # Stale follow-up (21:00) must be dropped, never nagging after reboot
    assert ID_QURAN_WIRD_FOLLOWUP not in by_id
    # Daily morning (06:00) and wird (18:00) must be rolled forward to May 11
    assert by_id[ID_ADHKAR_MORNING]["trigger_at_ms"] == int(_dt(2026, 5, 11, 6, 0).timestamp() * 1000)
    assert by_id[ID_QURAN_WIRD]["trigger_at_ms"] == int(_dt(2026, 5, 11, 18, 0).timestamp() * 1000)


def test_storage_persists_new_notification_settings(tmp_path: Path):
    store = LocalStorage(db_path=tmp_path / "test.db")
    s0 = store.get_settings()
    assert s0["adhkar_morning_reminder_enabled"] is False
    assert s0["adhkar_evening_reminder_enabled"] is False
    assert s0["quran_reminder_enabled"] is False
    assert s0["quran_followup_delay_hours"] == 3

    updated = store.update_settings(
        {
            "adhkar_morning_reminder_enabled": True,
            "adhkar_evening_reminder_enabled": False,
            "adhkar_morning_time": "05:45",
            "quran_reminder_enabled": True,
            "quran_reminder_time": "19:30",
            "quran_followup_enabled": True,
            "quran_followup_delay_hours": 2,
        }
    )
    assert updated["adhkar_morning_reminder_enabled"] is True
    assert updated["adhkar_evening_reminder_enabled"] is False
    assert updated["adhkar_reminders_enabled"] is True
    assert updated["adhkar_morning_time"] == "05:45"
    assert updated["quran_reminder_enabled"] is True
    assert updated["quran_reminder_time"] == "19:30"
    assert updated["quran_followup_delay_hours"] == 2


def test_fasting_reminders_opt_in_white_days_and_mon_thu():
    from datetime import datetime, timezone
    from tasmee3.notifications import compute_notification_schedule, gregorian_to_hijri

    hy, hm, hd = gregorian_to_hijri(2026, 12, 31)
    assert hy >= 1447 and 1 <= hm <= 12 and 1 <= hd <= 30

    now = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)
    # Default off -> zero fasting reminders (no spam)
    default_sched = compute_notification_schedule({}, now=now)
    assert not any(r.key.startswith("fasting_") for r in default_sched)

    # Opt-in white days + Mon/Thu -> schedules white day eve/morning + next Mon/Thu eve
    opt_in_sched = compute_notification_schedule(
        {
            "fasting_white_days_enabled": True,
            "fasting_mon_thu_enabled": True,
            "fasting_eve_time": "20:00",
            "fasting_morning_time": "05:30",
        },
        now=now,
    )
    keys = {r.key for r in opt_in_sched}
    assert "fasting_white_morning" in keys or "fasting_white_eve" in keys
    assert "fasting_mon_thu" in keys
