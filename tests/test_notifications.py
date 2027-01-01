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


def test_fasting_mon_thu_default_1800_adjustable_and_survives_reboot():
    # Wednesday 2026-06-10 10:00 -> reminder for Thursday fasting fires Wednesday 18:00
    wed = datetime(2026, 6, 10, 10, 0, tzinfo=timezone.utc)
    sched = compute_notification_schedule({"fasting_mon_thu_enabled": True}, now=wed)
    assert len(sched) == 1
    r = sched[0]
    assert r.key == "fasting_mon_thu"
    dt = datetime.fromisoformat(r.trigger_iso)
    assert dt.weekday() == 2  # Wednesday (day before Thursday)
    assert (dt.hour, dt.minute) == (18, 0)

    # Adjustable time (e.g. 19:30)
    sched_adj = compute_notification_schedule(
        {"fasting_mon_thu_enabled": True, "fasting_mon_thu_time": "19:30"},
        now=wed,
    )
    dt_adj = datetime.fromisoformat(sched_adj[0].trigger_iso)
    assert (dt_adj.hour, dt_adj.minute) == (19, 30)

    # Survives reboot: if device was off past Wednesday 18:00, rolls to Sunday 18:00
    after_boot = datetime(2026, 6, 11, 9, 0, tzinfo=timezone.utc)
    rescheduled = reschedule_after_reboot([r.to_dict()], now=after_boot)
    assert len(rescheduled) == 1
    new_dt = datetime.fromtimestamp(rescheduled[0]["trigger_at_ms"] / 1000.0, tz=timezone.utc)
    assert new_dt.weekday() == 6  # Sunday (day before Monday)
    assert (new_dt.hour, new_dt.minute) == (18, 0)


def test_friday_kahf_and_salawat_reminders_opt_in_adjustable_and_reboot():
    # Thursday 2026-06-11 10:00 -> next Friday is 2026-06-12
    thu = datetime(2026, 6, 11, 10, 0, tzinfo=timezone.utc)
    # Off by default
    assert compute_notification_schedule({}, now=thu) == []

    sched = compute_notification_schedule(
        {
            "friday_kahf_enabled": True,
            "friday_salawat_enabled": True,
        },
        now=thu,
    )
    by_key = {r.key: r for r in sched}
    assert "friday_kahf" in by_key
    assert "friday_salawat" in by_key

    kahf_dt = datetime.fromisoformat(by_key["friday_kahf"].trigger_iso)
    assert kahf_dt.weekday() == 4  # Friday
    assert (kahf_dt.hour, kahf_dt.minute) == (9, 0)
    assert by_key["friday_kahf"].action == "friday_kahf"

    salawat_dt = datetime.fromisoformat(by_key["friday_salawat"].trigger_iso)
    assert salawat_dt.weekday() == 4  # Friday
    assert (salawat_dt.hour, salawat_dt.minute) == (14, 0)
    assert "ﷺ" in by_key["friday_salawat"].title

    # Adjustable times + reboot keeps Friday weekday
    sched_adj = compute_notification_schedule(
        {
            "friday_kahf_enabled": True,
            "friday_kahf_time": "08:15",
            "friday_salawat_enabled": True,
            "friday_salawat_time": "16:30",
        },
        now=thu,
    )
    by_key_adj = {r.key: r for r in sched_adj}
    assert (datetime.fromisoformat(by_key_adj["friday_kahf"].trigger_iso).hour,
            datetime.fromisoformat(by_key_adj["friday_kahf"].trigger_iso).minute) == (8, 15)
    assert (datetime.fromisoformat(by_key_adj["friday_salawat"].trigger_iso).hour,
            datetime.fromisoformat(by_key_adj["friday_salawat"].trigger_iso).minute) == (16, 30)

    next_sat = datetime(2026, 6, 13, 12, 0, tzinfo=timezone.utc)
    rescheduled = reschedule_after_reboot([r.to_dict() for r in sched_adj], now=next_sat)
    assert len(rescheduled) == 2
    for item in rescheduled:
        dt = datetime.fromtimestamp(item["trigger_at_ms"] / 1000.0, tz=timezone.utc)
        assert dt.weekday() == 4  # Still Friday after reboot!


def test_salawat_daily_vs_friday_and_custom_count_wording():
    # Wednesday 2026-06-10 10:00
    wed = datetime(2026, 6, 10, 10, 0, tzinfo=timezone.utc)
    sched_daily = compute_notification_schedule(
        {
            "friday_salawat_enabled": True,
            "salawat_schedule": "daily",
            "salawat_target_count": 500,
            "friday_salawat_time": "15:00",
        },
        now=wed,
    )
    assert len(sched_daily) == 1
    r = sched_daily[0]
    assert r.key == "salawat_daily"
    assert r.action == "friday_salawat"
    assert r.is_followup is False
    assert "٥٠٠" in r.body
    assert "صلِّ على النبي ﷺ" in r.body
    dt = datetime.fromisoformat(r.trigger_iso)
    assert dt.weekday() == 2  # Same day Wednesday at 15:00
    assert (dt.hour, dt.minute) == (15, 0)

    # Friday-only with custom count 333
    sched_fri = compute_notification_schedule(
        {
            "friday_salawat_enabled": True,
            "salawat_schedule": "friday",
            "salawat_target_count": 333,
            "friday_salawat_time": "14:00",
        },
        now=wed,
    )
    assert len(sched_fri) == 1
    rf = sched_fri[0]
    assert rf.key == "friday_salawat"
    assert "٣٣٣" in rf.body
    dt_f = datetime.fromisoformat(rf.trigger_iso)
    assert dt_f.weekday() == 4  # Friday


def test_android_reminder_scheduler_tracks_all_ids_and_repeat_modes():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    java = (
        root
        / "mobile"
        / "plugins"
        / "tasmee-notifications"
        / "android"
        / "src"
        / "main"
        / "java"
        / "com"
        / "tasmee3"
        / "notifications"
        / "ReminderScheduler.java"
    ).read_text(encoding="utf-8")
    for rid in ("1001", "1002", "1003", "1004", "1098", "1105", "1106", "1107", "1108", "1109"):
        assert rid in java, f"ReminderScheduler.java must track ID {rid}"
    assert "Calendar.FRIDAY" in java
    assert "Calendar.SUNDAY" in java
    assert "Calendar.WEDNESDAY" in java
