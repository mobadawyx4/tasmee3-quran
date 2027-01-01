"""Local SQLite persistence for settings and recitation check history."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from tasmee3.config import DEFAULT_UNCERTAIN_THRESHOLD, get_db_path, get_saved_recordings_dir

_HHMM_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
TOTAL_MUSHAF_PAGES = 604
ALLOWED_QURAN_KHATMAH_DAYS = (30, 60, 90)

DEFAULT_SETTINGS: dict[str, Any] = {
    "mode": "normal",  # "light" | "normal" | "strict"
    "alert_sensitivity": "calm",  # "calm" | "normal" | "strict"
    "reciter": "alafasy",  # "alafasy" | "husary"
    "mic_gain": 1.0,  # Per-device calibrated gain multiplier (0.25 - 6.0)
    "mic_calibrated": False,
    "confidence_threshold": DEFAULT_UNCERTAIN_THRESHOLD,
    "hide_text_default": True,
    "save_recordings": False,
    "live_alert_sound": True,
    "adhkar_reminders_enabled": False,
    "adhkar_morning_reminder_enabled": False,
    "adhkar_evening_reminder_enabled": False,
    "adhkar_morning_time": "06:00",
    "adhkar_evening_time": "17:00",
    "adhkar_sleep_reminder_enabled": False,
    "adhkar_sleep_time": "22:30",
    "adhkar_after_prayer_reminder_enabled": False,
    "adhkar_after_prayer_delay_minutes": 15,
    "prayer_city": "cairo",
    "prayer_method": "egypt",
    "quran_wird_mode": "pages",  # "pages" | "khatmah"
    "quran_daily_goal_pages": 5,
    "quran_khatmah_days": 30,
    "quran_reminder_enabled": False,
    "quran_reminder_time": "18:00",
    "quran_followup_enabled": True,
    "quran_followup_delay_hours": 3,
    "fasting_mon_thu_enabled": False,
    "fasting_mon_thu_time": "18:00",
    "friday_kahf_enabled": False,
    "friday_kahf_time": "09:00",
    "friday_salawat_enabled": False,
    "friday_salawat_time": "14:00",
    "salawat_schedule": "friday",  # "friday" | "daily"
    "salawat_target_count": 100,
}


class LocalStorage:
    """Thread-safe local SQLite storage for user settings and session history."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self._db_path = db_path or get_db_path()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            # The retired online mode stored these settings on older installs.
            conn.execute(
                "DELETE FROM settings WHERE key IN ('tasmee_mode', 'online_consent')"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS false_alarm_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    surah INTEGER NOT NULL,
                    ayah INTEGER NOT NULL,
                    expected_word TEXT NOT NULL,
                    heard_phonemes TEXT NOT NULL,
                    strictness_mode TEXT NOT NULL,
                    alert_sensitivity TEXT NOT NULL,
                    confidence REAL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    surah INTEGER NOT NULL,
                    surah_name_ar TEXT NOT NULL,
                    start_ayah INTEGER NOT NULL,
                    end_ayah INTEGER NOT NULL,
                    mode TEXT NOT NULL,
                    score REAL NOT NULL,
                    correct_count INTEGER NOT NULL,
                    missing_count INTEGER NOT NULL,
                    extra_count INTEGER NOT NULL,
                    substituted_count INTEGER NOT NULL,
                    uncertain_count INTEGER NOT NULL,
                    diacritic_warning_count INTEGER NOT NULL,
                    duration_seconds REAL NOT NULL,
                    raw_transcription TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    saved_audio_path TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mistakes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    surah INTEGER NOT NULL,
                    surah_name_ar TEXT NOT NULL,
                    ayah INTEGER NOT NULL,
                    word_index_in_ayah INTEGER NOT NULL,
                    expected_word TEXT NOT NULL,
                    last_actual_word TEXT,
                    error_type TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 1,
                    last_seen_at TEXT NOT NULL,
                    UNIQUE(surah, ayah, word_index_in_ayah)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS adhkar_daily_progress (
                    day_date TEXT NOT NULL,
                    category_id TEXT NOT NULL,
                    current_index INTEGER NOT NULL DEFAULT 0,
                    counts_json TEXT NOT NULL DEFAULT '{}',
                    completed INTEGER NOT NULL DEFAULT 0,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (day_date, category_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quran_daily_progress (
                    day_date TEXT PRIMARY KEY,
                    pages_json TEXT NOT NULL DEFAULT '[]',
                    completed INTEGER NOT NULL DEFAULT 0,
                    manual_complete INTEGER NOT NULL DEFAULT 0,
                    completed_at TEXT,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quran_bookmark (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    page INTEGER NOT NULL,
                    surah INTEGER NOT NULL,
                    ayah INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quran_khatmah (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    start_date TEXT NOT NULL,
                    goal_days INTEGER NOT NULL,
                    pages_json TEXT NOT NULL DEFAULT '[]',
                    completed INTEGER NOT NULL DEFAULT 0,
                    completed_at TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quran_favorites (
                    surah INTEGER NOT NULL,
                    ayah INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (surah, ayah)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quran_notes (
                    surah INTEGER NOT NULL,
                    ayah INTEGER NOT NULL,
                    note TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (surah, ayah)
                )
                """
            )
            conn.commit()

    def get_settings(self) -> dict[str, Any]:
        result = dict(DEFAULT_SETTINGS)
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            for row in rows:
                key = row["key"]
                if key in DEFAULT_SETTINGS:
                    try:
                        result[key] = json.loads(row["value"])
                    except json.JSONDecodeError:
                        pass
        return result

    def update_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        cleaned: dict[str, Any] = {}
        if "mode" in updates:
            mode = str(updates["mode"])
            if mode not in ("light", "normal", "strict"):
                raise ValueError("mode must be 'light', 'normal', or 'strict'.")
            cleaned["mode"] = mode
        if "alert_sensitivity" in updates:
            sens = str(updates["alert_sensitivity"]).strip().lower()
            if sens not in ("calm", "normal", "strict"):
                raise ValueError("alert_sensitivity must be 'calm', 'normal', or 'strict'.")
            cleaned["alert_sensitivity"] = sens
        if "reciter" in updates:
            from tasmee3.reciter import RECITERS

            rec = str(updates["reciter"]).strip().lower()
            if rec not in RECITERS:
                raise ValueError(f"Unsupported reciter: {rec}")
            cleaned["reciter"] = rec
        if "mic_gain" in updates:
            try:
                mg = float(updates["mic_gain"])
            except (TypeError, ValueError) as exc:
                raise ValueError("mic_gain must be a number.") from exc
            if not (0.25 <= mg <= 6.0):
                raise ValueError("mic_gain must be between 0.25 and 6.0.")
            cleaned["mic_gain"] = round(mg, 3)
        if "mic_calibrated" in updates:
            cleaned["mic_calibrated"] = bool(updates["mic_calibrated"])
        if "confidence_threshold" in updates:
            th = float(updates["confidence_threshold"])
            if not (0.1 <= th <= 0.95):
                raise ValueError("confidence_threshold must be between 0.1 and 0.95.")
            cleaned["confidence_threshold"] = round(th, 2)
        if "hide_text_default" in updates:
            cleaned["hide_text_default"] = bool(updates["hide_text_default"])
        if "save_recordings" in updates:
            cleaned["save_recordings"] = bool(updates["save_recordings"])
        if "live_alert_sound" in updates:
            cleaned["live_alert_sound"] = bool(updates["live_alert_sound"])
        if "adhkar_morning_reminder_enabled" in updates:
            cleaned["adhkar_morning_reminder_enabled"] = bool(
                updates["adhkar_morning_reminder_enabled"]
            )
        if "adhkar_evening_reminder_enabled" in updates:
            cleaned["adhkar_evening_reminder_enabled"] = bool(
                updates["adhkar_evening_reminder_enabled"]
            )
        if "adhkar_reminders_enabled" in updates:
            legacy_val = bool(updates["adhkar_reminders_enabled"])
            cleaned["adhkar_reminders_enabled"] = legacy_val
            if (
                "adhkar_morning_reminder_enabled" not in updates
                and "adhkar_evening_reminder_enabled" not in updates
            ):
                cleaned["adhkar_morning_reminder_enabled"] = legacy_val
                cleaned["adhkar_evening_reminder_enabled"] = legacy_val
        elif (
            "adhkar_morning_reminder_enabled" in cleaned
            or "adhkar_evening_reminder_enabled" in cleaned
        ):
            current = self.get_settings()
            m_on = cleaned.get(
                "adhkar_morning_reminder_enabled",
                current.get("adhkar_morning_reminder_enabled", False),
            )
            e_on = cleaned.get(
                "adhkar_evening_reminder_enabled",
                current.get("adhkar_evening_reminder_enabled", False),
            )
            cleaned["adhkar_reminders_enabled"] = bool(m_on or e_on)
        if "adhkar_morning_time" in updates:
            t_val = str(updates["adhkar_morning_time"]).strip()
            if not _HHMM_RE.match(t_val):
                raise ValueError("adhkar_morning_time must be in HH:MM 24-hour format.")
            cleaned["adhkar_morning_time"] = t_val
        if "adhkar_evening_time" in updates:
            t_val = str(updates["adhkar_evening_time"]).strip()
            if not _HHMM_RE.match(t_val):
                raise ValueError("adhkar_evening_time must be in HH:MM 24-hour format.")
            cleaned["adhkar_evening_time"] = t_val
        for bool_key in (
            "adhkar_sleep_reminder_enabled",
            "adhkar_after_prayer_reminder_enabled",
            "fasting_mon_thu_enabled",
            "friday_kahf_enabled",
            "friday_salawat_enabled",
        ):
            if bool_key in updates:
                cleaned[bool_key] = bool(updates[bool_key])
        for time_key in (
            "adhkar_sleep_time",
            "fasting_mon_thu_time",
            "friday_kahf_time",
            "friday_salawat_time",
        ):
            if time_key in updates:
                t_val = str(updates[time_key]).strip()
                if not _HHMM_RE.match(t_val):
                    raise ValueError(f"{time_key} must be in HH:MM 24-hour format.")
                cleaned[time_key] = t_val
        if "adhkar_after_prayer_delay_minutes" in updates:
            try:
                delay_m = int(updates["adhkar_after_prayer_delay_minutes"])
            except (TypeError, ValueError) as exc:
                raise ValueError("adhkar_after_prayer_delay_minutes must be an integer.") from exc
            if delay_m < 0 or delay_m > 60:
                raise ValueError("adhkar_after_prayer_delay_minutes must be between 0 and 60.")
            cleaned["adhkar_after_prayer_delay_minutes"] = delay_m
        if "prayer_city" in updates:
            cleaned["prayer_city"] = str(updates["prayer_city"]).strip().lower() or "cairo"
        if "prayer_method" in updates:
            cleaned["prayer_method"] = str(updates["prayer_method"]).strip().lower() or "egypt"
        if "salawat_schedule" in updates:
            s_sched = str(updates["salawat_schedule"]).strip().lower()
            if s_sched not in ("friday", "daily"):
                raise ValueError("salawat_schedule must be 'friday' or 'daily'.")
            cleaned["salawat_schedule"] = s_sched
        if "salawat_target_count" in updates:
            try:
                s_cnt = int(updates["salawat_target_count"])
            except (TypeError, ValueError) as exc:
                raise ValueError("salawat_target_count must be an integer.") from exc
            if s_cnt < 1 or s_cnt > 100000:
                raise ValueError("salawat_target_count must be between 1 and 100000.")
            cleaned["salawat_target_count"] = s_cnt
        if "quran_wird_mode" in updates:
            q_mode = str(updates["quran_wird_mode"]).strip()
            if q_mode not in ("pages", "khatmah"):
                raise ValueError("quran_wird_mode must be 'pages' or 'khatmah'.")
            cleaned["quran_wird_mode"] = q_mode
        if "quran_daily_goal_pages" in updates:
            try:
                goal_pages = int(updates["quran_daily_goal_pages"])
            except (TypeError, ValueError) as exc:
                raise ValueError("quran_daily_goal_pages must be an integer.") from exc
            if goal_pages < 1 or goal_pages > TOTAL_MUSHAF_PAGES:
                raise ValueError(f"quran_daily_goal_pages must be between 1 and {TOTAL_MUSHAF_PAGES}.")
            cleaned["quran_daily_goal_pages"] = goal_pages
        if "quran_khatmah_days" in updates:
            try:
                k_days = int(updates["quran_khatmah_days"])
            except (TypeError, ValueError) as exc:
                raise ValueError("quran_khatmah_days must be one of 30, 60, or 90.") from exc
            if k_days not in ALLOWED_QURAN_KHATMAH_DAYS:
                raise ValueError("quran_khatmah_days must be one of 30, 60, or 90.")
            cleaned["quran_khatmah_days"] = k_days
        if "quran_reminder_enabled" in updates:
            cleaned["quran_reminder_enabled"] = bool(updates["quran_reminder_enabled"])
        if "quran_followup_enabled" in updates:
            cleaned["quran_followup_enabled"] = bool(updates["quran_followup_enabled"])
        if "quran_followup_delay_hours" in updates:
            try:
                delay_h = int(updates["quran_followup_delay_hours"])
            except (TypeError, ValueError) as exc:
                raise ValueError("quran_followup_delay_hours must be an integer.") from exc
            if delay_h < 0 or delay_h > 12:
                raise ValueError("quran_followup_delay_hours must be between 0 and 12.")
            cleaned["quran_followup_delay_hours"] = delay_h
        if "quran_reminder_time" in updates:
            r_time = str(updates["quran_reminder_time"]).strip()
            if not _HHMM_RE.match(r_time):
                raise ValueError("quran_reminder_time must be in HH:MM 24-hour format.")
            cleaned["quran_reminder_time"] = r_time

        if cleaned:
            with self._lock, self._connect() as conn:
                for key, value in cleaned.items():
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (key, json.dumps(value)),
                    )
                if "quran_khatmah_days" in cleaned:
                    conn.execute(
                        "UPDATE quran_khatmah SET goal_days = ? WHERE completed = 0",
                        (cleaned["quran_khatmah_days"],),
                    )
                conn.commit()
        return self.get_settings()

    def save_session(
        self,
        *,
        surah: int,
        surah_name_ar: str,
        start_ayah: int,
        end_ayah: int,
        mode: str,
        score: float,
        counts: dict[str, int],
        duration_seconds: float,
        raw_transcription: str,
        result_payload: dict[str, Any],
        saved_audio_path: Optional[str] = None,
    ) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO sessions (
                    created_at, surah, surah_name_ar, start_ayah, end_ayah,
                    mode, score, correct_count, missing_count, extra_count,
                    substituted_count, uncertain_count, diacritic_warning_count,
                    duration_seconds, raw_transcription, result_json, saved_audio_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    surah,
                    surah_name_ar,
                    start_ayah,
                    end_ayah,
                    mode,
                    float(score),
                    int(counts.get("correct", 0)),
                    int(counts.get("missing", 0)),
                    int(counts.get("extra", 0)),
                    int(counts.get("substituted", 0)),
                    int(counts.get("uncertain", 0)),
                    int(counts.get("diacritic_possible", 0)),
                    float(duration_seconds),
                    raw_transcription,
                    json.dumps(result_payload, ensure_ascii=False),
                    saved_audio_path,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, surah, surah_name_ar, start_ayah, end_ayah,
                       mode, score, correct_count, missing_count, extra_count,
                       substituted_count, uncertain_count, diacritic_warning_count,
                       duration_seconds
                FROM sessions
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_session(self, session_id: int) -> Optional[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                return None
            data = dict(row)
            data["result"] = json.loads(data.pop("result_json"))
            return data

    def delete_session(self, session_id: int) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT saved_audio_path FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                return False
            if row["saved_audio_path"]:
                Path(row["saved_audio_path"]).unlink(missing_ok=True)
            conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()
            return True

    def clear_sessions(self) -> int:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT saved_audio_path FROM sessions WHERE saved_audio_path IS NOT NULL"
            ).fetchall()
            for r in rows:
                Path(r["saved_audio_path"]).unlink(missing_ok=True)
            cur = conn.execute("DELETE FROM sessions")
            conn.commit()
            return int(cur.rowcount)

    # ---------- Privacy: local data usage & full wipe ----------
    def _recordings_dir_usage(self) -> tuple[int, int]:
        rec_dir = get_saved_recordings_dir()
        total = 0
        count = 0
        if rec_dir.exists():
            for path in rec_dir.rglob("*"):
                try:
                    if path.is_file():
                        total += path.stat().st_size
                        count += 1
                except OSError:
                    continue
        return total, count

    def get_user_data_usage(self) -> dict[str, Any]:
        """Return sizes and row counts of all local user data for the privacy screen."""
        db_bytes = 0
        try:
            if self._db_path.exists():
                db_bytes = self._db_path.stat().st_size
        except OSError:
            db_bytes = 0
        recordings_bytes, recordings_count = self._recordings_dir_usage()
        with self._lock, self._connect() as conn:
            def _count(table: str) -> int:
                try:
                    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                except sqlite3.Error:
                    return 0

            counts = {
                "sessions": _count("sessions"),
                "mistakes": _count("mistakes"),
                "false_alarm_reports": _count("false_alarm_reports"),
                "adhkar_days": _count("adhkar_daily_progress"),
                "quran_days": _count("quran_daily_progress"),
                "quran_favorites": _count("quran_favorites"),
                "quran_notes": _count("quran_notes"),
            }
        return {
            "total_bytes": db_bytes + recordings_bytes,
            "db_bytes": db_bytes,
            "recordings_bytes": recordings_bytes,
            "recordings_count": recordings_count,
            "counts": counts,
        }

    def wipe_all_user_data(self) -> dict[str, Any]:
        """Erase all local user content: history, mistakes, reports, Quran/Adhkar progress, recordings.

        App settings (strictness, reminders, reciter, mic calibration) are intentionally preserved.
        """
        before = self.get_user_data_usage()
        deleted_files = 0
        rec_dir = get_saved_recordings_dir()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT saved_audio_path FROM sessions WHERE saved_audio_path IS NOT NULL"
            ).fetchall()
            audio_paths = {str(r["saved_audio_path"]) for r in rows if r["saved_audio_path"]}
            # Also remove any stray recordings not referenced by a session row.
            if rec_dir.exists():
                for path in rec_dir.rglob("*"):
                    try:
                        if path.is_file():
                            audio_paths.add(str(path))
                    except OSError:
                        continue
            for path_str in audio_paths:
                try:
                    Path(path_str).unlink(missing_ok=True)
                    deleted_files += 1
                except OSError:
                    pass

            tables = (
                "sessions",
                "mistakes",
                "false_alarm_reports",
                "adhkar_daily_progress",
                "quran_daily_progress",
                "quran_bookmark",
                "quran_khatmah",
                "quran_favorites",
                "quran_notes",
            )
            cleared: dict[str, int] = {}
            for table in tables:
                try:
                    cur = conn.execute(f"DELETE FROM {table}")
                    cleared[table] = int(cur.rowcount)
                except sqlite3.Error:
                    cleared[table] = 0
            conn.commit()
            try:
                conn.execute("VACUUM")
            except sqlite3.Error:
                pass
        after = self.get_user_data_usage()
        return {
            "wiped": True,
            "deleted_files": deleted_files,
            "cleared": cleared,
            "freed_bytes": max(0, int(before["total_bytes"]) - int(after["total_bytes"])),
            "usage": after,
        }

    # ---------- Mistakes Log («أخطائي») ----------
    def record_mistakes(
        self,
        *,
        surah: int,
        surah_name_ar: str,
        word_diffs: list[dict[str, Any]],
    ) -> int:
        """Record recurring word mistakes (missing, substituted, hinted) into local mistakes table.

        Low-confidence uncertain words are never recorded as mistakes.
        """
        now = datetime.now(timezone.utc).isoformat()
        recorded = 0
        with self._lock, self._connect() as conn:
            for w in word_diffs:
                status = w.get("status")
                if status not in ("missing", "substituted", "hinted"):
                    continue
                ayah = w.get("ayah")
                w_idx = w.get("word_index_in_ayah")
                exp_word = w.get("expected")
                if ayah is None or w_idx is None or not exp_word:
                    continue
                conn.execute(
                    """
                    INSERT INTO mistakes (
                        surah, surah_name_ar, ayah, word_index_in_ayah,
                        expected_word, last_actual_word, error_type, count, last_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                    ON CONFLICT(surah, ayah, word_index_in_ayah) DO UPDATE SET
                        expected_word = excluded.expected_word,
                        last_actual_word = excluded.last_actual_word,
                        error_type = excluded.error_type,
                        count = mistakes.count + 1,
                        last_seen_at = excluded.last_seen_at
                    """,
                    (
                        int(surah),
                        surah_name_ar,
                        int(ayah),
                        int(w_idx),
                        str(exp_word),
                        w.get("actual"),
                        str(status),
                        now,
                    ),
                )
                recorded += 1
            conn.commit()
        return recorded

    def list_mistakes_grouped(self) -> dict[str, Any]:
        """Return past mistakes grouped by (surah, ayah) ordered by highest frequency then recency."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, surah, surah_name_ar, ayah, word_index_in_ayah,
                       expected_word, last_actual_word, error_type, count, last_seen_at
                FROM mistakes
                ORDER BY count DESC, last_seen_at DESC
                """
            ).fetchall()

        groups_map: dict[tuple[int, int], dict[str, Any]] = {}
        total_occurrences = 0
        surahs_seen: set[int] = set()

        for r in rows:
            row = dict(r)
            total_occurrences += int(row["count"])
            surahs_seen.add(int(row["surah"]))
            key = (int(row["surah"]), int(row["ayah"]))
            if key not in groups_map:
                groups_map[key] = {
                    "surah": int(row["surah"]),
                    "surah_name_ar": row["surah_name_ar"],
                    "ayah": int(row["ayah"]),
                    "total_count": 0,
                    "last_seen_at": row["last_seen_at"],
                    "words": [],
                }
            g = groups_map[key]
            g["total_count"] += int(row["count"])
            if row["last_seen_at"] > g["last_seen_at"]:
                g["last_seen_at"] = row["last_seen_at"]
            g["words"].append(row)

        # Sort words inside each ayah by their position in the ayah, groups by total_count DESC
        groups = list(groups_map.values())
        for g in groups:
            g["words"].sort(key=lambda x: x["word_index_in_ayah"])
        groups.sort(key=lambda g: (-g["total_count"], g["surah"], g["ayah"]))

        return {
            "total_unique_mistakes": len(rows),
            "total_occurrences": total_occurrences,
            "surahs_count": len(surahs_seen),
            "groups": groups,
        }

    def delete_mistake(self, mistake_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM mistakes WHERE id = ?", (mistake_id,))
            conn.commit()
            return cur.rowcount > 0

    def clear_mistakes(self) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM mistakes")
            conn.commit()
            return int(cur.rowcount)

    # ---------- Adhkar Daily Progress & Daily Wird Streak ----------
    @staticmethod
    def _validate_day(day_date: Optional[str]) -> str:
        if not day_date:
            return date.today().isoformat()
        parsed = date.fromisoformat(str(day_date).strip())
        return parsed.isoformat()

    def get_adhkar_day_progress(self, day_date: Optional[str] = None) -> dict[str, dict[str, Any]]:
        """Return saved progress per category for a given local YYYY-MM-DD date."""
        day_str = self._validate_day(day_date)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT category_id, current_index, counts_json, completed, completed_at, updated_at
                FROM adhkar_daily_progress
                WHERE day_date = ?
                """,
                (day_str,),
            ).fetchall()
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            try:
                counts = json.loads(r["counts_json"]) if r["counts_json"] else {}
                if not isinstance(counts, dict):
                    counts = {}
            except json.JSONDecodeError:
                counts = {}
            out[r["category_id"]] = {
                "day_date": day_str,
                "category_id": r["category_id"],
                "current_index": int(r["current_index"]),
                "counts": {str(k): int(v) for k, v in counts.items()},
                "completed": bool(r["completed"]),
                "completed_at": r["completed_at"],
                "updated_at": r["updated_at"],
            }
        return out

    def get_adhkar_category_progress(
        self, category_id: str, day_date: Optional[str] = None
    ) -> dict[str, Any]:
        day_str = self._validate_day(day_date)
        all_day = self.get_adhkar_day_progress(day_str)
        return all_day.get(
            category_id,
            {
                "day_date": day_str,
                "category_id": category_id,
                "current_index": 0,
                "counts": {},
                "completed": False,
                "completed_at": None,
                "updated_at": None,
            },
        )

    def save_adhkar_progress(
        self,
        *,
        day_date: Optional[str],
        category_id: str,
        current_index: int,
        counts: dict[str, int],
        completed: bool,
    ) -> dict[str, Any]:
        day_str = self._validate_day(day_date)
        now = datetime.now(timezone.utc).isoformat()
        clean_counts = {str(k): max(0, int(v)) for k, v in counts.items()}
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                """
                SELECT completed, completed_at
                FROM adhkar_daily_progress
                WHERE day_date = ? AND category_id = ?
                """,
                (day_str, category_id),
            ).fetchone()
            completed_at: Optional[str] = None
            if completed:
                completed_at = (
                    existing["completed_at"]
                    if existing is not None and existing["completed"] and existing["completed_at"]
                    else now
                )
            conn.execute(
                """
                INSERT INTO adhkar_daily_progress (
                    day_date, category_id, current_index, counts_json, completed, completed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(day_date, category_id) DO UPDATE SET
                    current_index = excluded.current_index,
                    counts_json = excluded.counts_json,
                    completed = excluded.completed,
                    completed_at = excluded.completed_at,
                    updated_at = excluded.updated_at
                """,
                (
                    day_str,
                    category_id,
                    max(0, int(current_index)),
                    json.dumps(clean_counts, ensure_ascii=False),
                    1 if completed else 0,
                    completed_at,
                    now,
                ),
            )
            conn.commit()
        return {
            "day_date": day_str,
            "category_id": category_id,
            "current_index": max(0, int(current_index)),
            "counts": clean_counts,
            "completed": bool(completed),
            "completed_at": completed_at,
            "updated_at": now,
        }

    def reset_adhkar_progress(
        self, category_id: str, day_date: Optional[str] = None
    ) -> dict[str, Any]:
        day_str = self._validate_day(day_date)
        with self._lock, self._connect() as conn:
            conn.execute(
                "DELETE FROM adhkar_daily_progress WHERE day_date = ? AND category_id = ?",
                (day_str, category_id),
            )
            conn.commit()
        return {
            "day_date": day_str,
            "category_id": category_id,
            "current_index": 0,
            "counts": {},
            "completed": False,
            "completed_at": None,
            "updated_at": None,
        }

    def get_adhkar_wird_status(self, day_date: Optional[str] = None) -> dict[str, Any]:
        """Return today's morning/evening completion state and consecutive full-wird day streak."""
        day_str = self._validate_day(day_date)
        today_obj = date.fromisoformat(day_str)

        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT day_date, category_id
                FROM adhkar_daily_progress
                WHERE completed = 1 AND category_id IN ('morning', 'evening')
                """
            ).fetchall()
            today_completed_rows = conn.execute(
                """
                SELECT category_id
                FROM adhkar_daily_progress
                WHERE day_date = ? AND completed = 1
                """,
                (day_str,),
            ).fetchall()

        morning_days: set[date] = set()
        evening_days: set[date] = set()
        for r in rows:
            try:
                d_obj = date.fromisoformat(r["day_date"])
            except ValueError:
                continue
            if r["category_id"] == "morning":
                morning_days.add(d_obj)
            elif r["category_id"] == "evening":
                evening_days.add(d_obj)

        both_days = morning_days & evening_days
        morning_done = today_obj in morning_days
        evening_done = today_obj in evening_days
        today_both_done = today_obj in both_days

        # Consecutive days completing BOTH morning & evening.
        # If today is not yet complete, keep counting from yesterday so the user's active
        # streak stays visible while they are still completing today's morning/evening wird.
        streak_days = 0
        cursor = today_obj if today_both_done else (today_obj - timedelta(days=1))
        while cursor in both_days:
            streak_days += 1
            cursor -= timedelta(days=1)

        # Best historical consecutive streak
        best_streak = 0
        if both_days:
            sorted_days = sorted(both_days)
            run = 1
            best_streak = 1
            for i in range(1, len(sorted_days)):
                if (sorted_days[i] - sorted_days[i - 1]).days == 1:
                    run += 1
                else:
                    run = 1
                if run > best_streak:
                    best_streak = run

        return {
            "day_date": day_str,
            "morning_done": morning_done,
            "evening_done": evening_done,
            "today_both_done": today_both_done,
            "streak_days": streak_days,
            "best_streak_days": best_streak,
            "completed_categories_today": sorted(r["category_id"] for r in today_completed_rows),
        }

    # ---------- Quran Daily Wird, Bookmark & Khatmah ----------
    @staticmethod
    def _quran_target_pages(settings: dict[str, Any], khatmah_goal_days: Optional[int] = None) -> int:
        mode = settings.get("quran_wird_mode", "pages")
        if mode == "khatmah":
            days = int(khatmah_goal_days or settings.get("quran_khatmah_days", 30))
            return max(1, int(math.ceil(TOTAL_MUSHAF_PAGES / max(1, days))))
        return max(1, int(settings.get("quran_daily_goal_pages", 5)))

    @staticmethod
    def _parse_pages_json(raw: Optional[str]) -> list[int]:
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if not isinstance(data, list):
            return []
        out: set[int] = set()
        for v in data:
            try:
                p = int(v)
            except (TypeError, ValueError):
                continue
            if 1 <= p <= TOTAL_MUSHAF_PAGES:
                out.add(p)
        return sorted(out)

    def _get_or_create_quran_khatmah(self, day_str: str) -> dict[str, Any]:
        """Return the latest khatmah (active or most recently completed), creating the first one lazily."""
        settings = self.get_settings()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM quran_khatmah ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if row is None:
                goal_days = int(settings.get("quran_khatmah_days", 30))
                now = datetime.now(timezone.utc).isoformat()
                cur = conn.execute(
                    """
                    INSERT INTO quran_khatmah (start_date, goal_days, pages_json, completed, completed_at, created_at)
                    VALUES (?, ?, '[]', 0, NULL, ?)
                    """,
                    (day_str, goal_days, now),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM quran_khatmah WHERE id = ?", (int(cur.lastrowid),)
                ).fetchone()
        assert row is not None
        return {
            "id": int(row["id"]),
            "start_date": row["start_date"],
            "goal_days": int(row["goal_days"]),
            "pages": self._parse_pages_json(row["pages_json"]),
            "completed": bool(row["completed"]),
            "completed_at": row["completed_at"],
        }

    def _get_quran_daily_row(self, day_str: str) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM quran_daily_progress WHERE day_date = ?", (day_str,)
            ).fetchone()
        if row is None:
            return {
                "day_date": day_str,
                "pages": [],
                "completed": False,
                "manual_complete": False,
                "completed_at": None,
                "updated_at": None,
            }
        return {
            "day_date": day_str,
            "pages": self._parse_pages_json(row["pages_json"]),
            "completed": bool(row["completed"]),
            "manual_complete": bool(row["manual_complete"]),
            "completed_at": row["completed_at"],
            "updated_at": row["updated_at"],
        }

    def get_quran_bookmark(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM quran_bookmark WHERE id = 1").fetchone()
        if row is None:
            return {
                "page": 1,
                "surah": 1,
                "ayah": 1,
                "has_bookmark": False,
                "updated_at": None,
            }
        return {
            "page": int(row["page"]),
            "surah": int(row["surah"]),
            "ayah": int(row["ayah"]),
            "has_bookmark": True,
            "updated_at": row["updated_at"],
        }

    def set_quran_bookmark(self, page: int, surah: int, ayah: int) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO quran_bookmark (id, page, surah, ayah, updated_at)
                VALUES (1, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    page = excluded.page,
                    surah = excluded.surah,
                    ayah = excluded.ayah,
                    updated_at = excluded.updated_at
                """,
                (int(page), int(surah), int(ayah), now),
            )
            conn.commit()
        return {
            "page": int(page),
            "surah": int(surah),
            "ayah": int(ayah),
            "has_bookmark": True,
            "updated_at": now,
        }

    def set_quran_favorite(self, surah: int, ayah: int, favorite: bool = True) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            if favorite:
                conn.execute(
                    """
                    INSERT INTO quran_favorites (surah, ayah, created_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(surah, ayah) DO UPDATE SET created_at = excluded.created_at
                    """,
                    (int(surah), int(ayah), now),
                )
            else:
                conn.execute(
                    "DELETE FROM quran_favorites WHERE surah = ? AND ayah = ?",
                    (int(surah), int(ayah)),
                )
            conn.commit()
        return bool(favorite)

    def is_quran_favorite(self, surah: int, ayah: int) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM quran_favorites WHERE surah = ? AND ayah = ?",
                (int(surah), int(ayah)),
            ).fetchone()
        return row is not None

    def set_quran_note(self, surah: int, ayah: int, note: str) -> Optional[str]:
        text = str(note or "").strip()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            if not text:
                conn.execute(
                    "DELETE FROM quran_notes WHERE surah = ? AND ayah = ?",
                    (int(surah), int(ayah)),
                )
                conn.commit()
                return None
            conn.execute(
                """
                INSERT INTO quran_notes (surah, ayah, note, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(surah, ayah) DO UPDATE SET
                    note = excluded.note,
                    updated_at = excluded.updated_at
                """,
                (int(surah), int(ayah), text, now),
            )
            conn.commit()
        return text

    def get_quran_saved(self) -> dict[str, list[dict[str, Any]]]:
        with self._lock, self._connect() as conn:
            fav_rows = conn.execute(
                "SELECT surah, ayah, created_at FROM quran_favorites ORDER BY created_at DESC"
            ).fetchall()
            note_rows = conn.execute(
                "SELECT surah, ayah, note, updated_at FROM quran_notes ORDER BY updated_at DESC"
            ).fetchall()
        return {
            "favorites": [dict(r) for r in fav_rows],
            "notes": [dict(r) for r in note_rows],
        }

    def mark_quran_page_read(
        self,
        page: int,
        day_date: Optional[str] = None,
        *,
        read: bool = True,
    ) -> dict[str, Any]:
        day_str = self._validate_day(day_date)
        page_num = int(page)
        if page_num < 1 or page_num > TOTAL_MUSHAF_PAGES:
            raise ValueError(f"Page must be between 1 and {TOTAL_MUSHAF_PAGES}.")
        settings = self.get_settings()
        khatmah = self._get_or_create_quran_khatmah(day_str)
        target = self._quran_target_pages(settings, khatmah["goal_days"])
        now = datetime.now(timezone.utc).isoformat()
        day_stamp = f"{day_str}T{now.split('T', 1)[-1]}"

        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM quran_daily_progress WHERE day_date = ?", (day_str,)
            ).fetchone()
            pages = set(self._parse_pages_json(row["pages_json"])) if row else set()
            manual_complete = bool(row["manual_complete"]) if row else False
            completed_at = row["completed_at"] if row else None
            if read:
                pages.add(page_num)
            else:
                pages.discard(page_num)
            pages_sorted = sorted(pages)
            completed = manual_complete or len(pages_sorted) >= target
            if completed and not completed_at:
                completed_at = day_stamp
            if not completed:
                completed_at = None
            conn.execute(
                """
                INSERT INTO quran_daily_progress (
                    day_date, pages_json, completed, manual_complete, completed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(day_date) DO UPDATE SET
                    pages_json = excluded.pages_json,
                    completed = excluded.completed,
                    manual_complete = excluded.manual_complete,
                    completed_at = excluded.completed_at,
                    updated_at = excluded.updated_at
                """,
                (
                    day_str,
                    json.dumps(pages_sorted),
                    1 if completed else 0,
                    1 if manual_complete else 0,
                    completed_at,
                    now,
                ),
            )
            # Only the current (non-completed) khatmah accumulates newly read pages.
            if read and not khatmah["completed"]:
                khat_pages = set(khatmah["pages"])
                khat_pages.add(page_num)
                khat_pages_sorted = sorted(khat_pages)
                khat_done = len(khat_pages_sorted) >= TOTAL_MUSHAF_PAGES
                conn.execute(
                    """
                    UPDATE quran_khatmah
                    SET pages_json = ?,
                        completed = ?,
                        completed_at = CASE WHEN ? = 1 AND (completed_at IS NULL OR completed_at = '') THEN ? ELSE completed_at END
                    WHERE id = ?
                    """,
                    (
                        json.dumps(khat_pages_sorted),
                        1 if khat_done else 0,
                        1 if khat_done else 0,
                        day_stamp,
                        khatmah["id"],
                    ),
                )
            conn.commit()

        return self.get_quran_wird_status(day_str)

    def complete_quran_day(
        self,
        day_date: Optional[str] = None,
        page: Optional[int] = None,
    ) -> dict[str, Any]:
        day_str = self._validate_day(day_date)
        if page is not None:
            self.mark_quran_page_read(page, day_str, read=True)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM quran_daily_progress WHERE day_date = ?", (day_str,)
            ).fetchone()
            pages = self._parse_pages_json(row["pages_json"]) if row else []
            day_stamp = f"{day_str}T{now.split('T', 1)[-1]}"
            completed_at = row["completed_at"] if row and row["completed_at"] else day_stamp
            conn.execute(
                """
                INSERT INTO quran_daily_progress (
                    day_date, pages_json, completed, manual_complete, completed_at, updated_at
                ) VALUES (?, ?, 1, 1, ?, ?)
                ON CONFLICT(day_date) DO UPDATE SET
                    completed = 1,
                    manual_complete = 1,
                    completed_at = excluded.completed_at,
                    updated_at = excluded.updated_at
                """,
                (day_str, json.dumps(pages), completed_at, now),
            )
            conn.commit()
        return self.get_quran_wird_status(day_str)

    def start_new_quran_khatmah(
        self,
        goal_days: Optional[int] = None,
        day_date: Optional[str] = None,
    ) -> dict[str, Any]:
        day_str = self._validate_day(day_date)
        settings = self.get_settings()
        days = int(goal_days if goal_days is not None else settings.get("quran_khatmah_days", 30))
        if days not in ALLOWED_QURAN_KHATMAH_DAYS:
            raise ValueError("Khatmah days must be one of 30, 60, or 90.")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO quran_khatmah (start_date, goal_days, pages_json, completed, completed_at, created_at)
                VALUES (?, ?, '[]', 0, NULL, ?)
                """,
                (day_str, days, now),
            )
            conn.execute(
                """
                INSERT INTO quran_bookmark (id, page, surah, ayah, updated_at)
                VALUES (1, 1, 1, 1, ?)
                ON CONFLICT(id) DO UPDATE SET
                    page = 1, surah = 1, ayah = 1, updated_at = excluded.updated_at
                """,
                (now,),
            )
            conn.commit()
        return self.get_quran_wird_status(day_str)

    def get_quran_wird_status(self, day_date: Optional[str] = None) -> dict[str, Any]:
        """Return today's Quran reading progress, streak, bookmark, and khatmah math."""
        day_str = self._validate_day(day_date)
        today_obj = date.fromisoformat(day_str)
        settings = self.get_settings()
        khatmah = self._get_or_create_quran_khatmah(day_str)
        daily = self._get_quran_daily_row(day_str)
        target_pages = self._quran_target_pages(settings, khatmah["goal_days"])

        pages_read_today = len(daily["pages"])
        today_completed = bool(daily["completed"] or pages_read_today >= target_pages)
        today_progress_percent = min(
            100, int(round((pages_read_today / max(1, target_pages)) * 100))
        )

        with self._lock, self._connect() as conn:
            day_rows = conn.execute(
                "SELECT day_date, completed FROM quran_daily_progress"
            ).fetchall()
            completed_rows = conn.execute(
                "SELECT COUNT(*) AS c FROM quran_khatmah WHERE completed = 1"
            ).fetchone()

        completed_days: set[date] = set()
        for r in day_rows:
            if int(r["completed"]) != 1:
                continue
            try:
                completed_days.add(date.fromisoformat(r["day_date"]))
            except ValueError:
                continue
        if today_completed:
            completed_days.add(today_obj)

        cursor = today_obj if today_completed else (today_obj - timedelta(days=1))
        streak_days = 0
        while cursor in completed_days:
            streak_days += 1
            cursor -= timedelta(days=1)

        best_streak = 0
        if completed_days:
            sorted_days = sorted(completed_days)
            run = 1
            best_streak = 1
            for i in range(1, len(sorted_days)):
                if (sorted_days[i] - sorted_days[i - 1]).days == 1:
                    run += 1
                else:
                    run = 1
                if run > best_streak:
                    best_streak = run

        khat_pages_read = len(khatmah["pages"])
        remaining_pages = max(0, TOTAL_MUSHAF_PAGES - khat_pages_read)
        percent = round((khat_pages_read / TOTAL_MUSHAF_PAGES) * 100, 1)
        start_obj = date.fromisoformat(khatmah["start_date"])
        elapsed_days = max(1, (today_obj - start_obj).days + 1)
        daily_pace = round(khat_pages_read / elapsed_days, 2)
        if remaining_pages == 0:
            if khatmah["completed_at"]:
                try:
                    estimated = date.fromisoformat(str(khatmah["completed_at"])[:10]).isoformat()
                except ValueError:
                    estimated = day_str
            else:
                estimated = day_str
        else:
            pace_for_estimate = daily_pace if daily_pace > 0 else float(target_pages)
            days_needed = max(1, int(math.ceil(remaining_pages / pace_for_estimate)))
            estimated = (today_obj + timedelta(days=days_needed)).isoformat()

        khatmah_completed = bool(khatmah["completed"] or remaining_pages == 0)
        return {
            "day_date": day_str,
            "today": {
                "day_date": day_str,
                "pages": daily["pages"],
                "pages_read": pages_read_today,
                "target_pages": target_pages,
                "remaining_pages": max(0, target_pages - pages_read_today),
                "progress_percent": today_progress_percent,
                "completed": today_completed,
                "completed_at": daily["completed_at"],
            },
            "streak_days": streak_days,
            "best_streak_days": best_streak,
            "bookmark": self.get_quran_bookmark(),
            "khatmah": {
                "id": khatmah["id"],
                "start_date": khatmah["start_date"],
                "goal_days": khatmah["goal_days"],
                "target_pages": max(1, int(math.ceil(TOTAL_MUSHAF_PAGES / max(1, khatmah["goal_days"])))),
                "pages_read": khat_pages_read,
                "total_pages": TOTAL_MUSHAF_PAGES,
                "remaining_pages": remaining_pages,
                "percent": percent,
                "daily_pace": daily_pace,
                "estimated_finish_date": estimated,
                "completed": khatmah_completed,
                "completed_at": khatmah["completed_at"],
                "completed_count": int(completed_rows["c"]) if completed_rows else 0,
            },
            "settings": {
                "mode": settings.get("quran_wird_mode", "pages"),
                "daily_goal_pages": int(settings.get("quran_daily_goal_pages", 5)),
                "khatmah_days": int(settings.get("quran_khatmah_days", 30)),
            },
        }

    # ------------------------------------------------------------------
    # Local False-Alarm Reports ("دي مش غلطة / This is not a mistake")
    # ------------------------------------------------------------------

    def add_false_alarm_report(
        self,
        *,
        surah: int,
        ayah: int,
        expected_word: str,
        heard_phonemes: str = "",
        strictness_mode: str = "normal",
        alert_sensitivity: str = "calm",
        confidence: Optional[float] = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO false_alarm_reports
                    (created_at, surah, ayah, expected_word, heard_phonemes,
                     strictness_mode, alert_sensitivity, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    int(surah),
                    int(ayah),
                    str(expected_word or "").strip(),
                    str(heard_phonemes or "").strip(),
                    str(strictness_mode or "normal"),
                    str(alert_sensitivity or "calm"),
                    float(confidence) if confidence is not None else None,
                ),
            )
            conn.commit()
            row_id = int(cur.lastrowid)
        return {
            "id": row_id,
            "created_at": now,
            "surah": int(surah),
            "ayah": int(ayah),
            "expected_word": str(expected_word or "").strip(),
            "heard_phonemes": str(heard_phonemes or "").strip(),
            "strictness_mode": str(strictness_mode or "normal"),
            "alert_sensitivity": str(alert_sensitivity or "calm"),
            "confidence": float(confidence) if confidence is not None else None,
        }

    def list_false_alarm_reports(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, surah, ayah, expected_word, heard_phonemes,
                       strictness_mode, alert_sensitivity, confidence
                FROM false_alarm_reports
                ORDER BY id DESC
                LIMIT ?
                """,
                (max(1, min(int(limit), 1000)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_reviewable_exceptions(self, *, min_repeats: int = 3) -> list[dict[str, Any]]:
        """Return repeated 'دي مش غلطة' pairs for user review/undo (never silently auto-applied)."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT expected_word, heard_phonemes, COUNT(*) AS repeat_count,
                       MAX(created_at) AS last_reported_at
                FROM false_alarm_reports
                GROUP BY expected_word, heard_phonemes
                HAVING COUNT(*) >= ?
                ORDER BY repeat_count DESC, last_reported_at DESC
                """,
                (max(1, int(min_repeats)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_false_alarm_exception(self, expected_word: str, heard_phonemes: str) -> int:
        """Undo/remove a reviewable false-alarm exception."""
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                DELETE FROM false_alarm_reports
                WHERE expected_word = ? AND heard_phonemes = ?
                """,
                (str(expected_word).strip(), str(heard_phonemes).strip()),
            )
            conn.commit()
            return int(cur.rowcount)
