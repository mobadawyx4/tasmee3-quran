"""Local SQLite persistence for settings and recitation check history."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from tasmee3.config import DEFAULT_UNCERTAIN_THRESHOLD, get_db_path

DEFAULT_SETTINGS: dict[str, Any] = {
    "mode": "normal",  # "light" | "normal" | "strict"
    "confidence_threshold": DEFAULT_UNCERTAIN_THRESHOLD,
    "hide_text_default": True,
    "save_recordings": False,
    "live_alert_sound": True,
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

        if cleaned:
            with self._lock, self._connect() as conn:
                for key, value in cleaned.items():
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (key, json.dumps(value)),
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
