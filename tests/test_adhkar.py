"""Tests for the offline Adhkar (أذكار) corpus, progress/resume, daily wird streak, and reminders."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.adhkar import AdhkarCorpus, get_adhkar_corpus
from tasmee3.api.app import create_app
from tasmee3.config import ADHKAR_JSON, PACKAGE_DIR
from tasmee3.model_manager import ModelManager
from tasmee3.storage import LocalStorage


def _build_client(tmp_path: Path) -> tuple[TestClient, LocalStorage]:
    db = LocalStorage(db_path=tmp_path / "test_adhkar.db")
    mm = ModelManager(model_path=tmp_path / "missing_model.bin")
    app = create_app(model_manager=mm, storage=db)
    return TestClient(app), db


def _complete_all_counts(corpus: AdhkarCorpus, category_id: str) -> dict[str, int]:
    cat = corpus.get_category(category_id)
    return {str(it.index): it.count for it in cat.items}


def test_adhkar_corpus_integrity_and_verbatim_source():
    corpus = get_adhkar_corpus()
    expected_ids = [
        "morning",
        "evening",
        "sleep",
        "waking",
        "after_prayer",
        "mosque_home_restroom",
        "travel",
        "food",
        "wudu",
        "distress",
        "ruqyah",
        "misc",
    ]
    cats = corpus.list_categories()
    assert [c["id"] for c in cats] == expected_ids
    assert corpus.category_count == 12
    assert corpus.source_chapter_count == 133
    assert corpus.total_items >= 150

    # Verify every dhikr text, count, and reference is preserved verbatim from bundled Hisn al-Muslim JSON
    raw_source = json.loads(ADHKAR_JSON.read_text(encoding="utf-8"))
    for cid in expected_ids:
        cat = corpus.get_category(cid)
        expected_entries = []
        for ch_key in cat.chapters:
            expected_entries.extend(raw_source[ch_key]["Adhkar"])
        assert len(cat.items) == len(expected_entries)
        for item, src in zip(cat.items, expected_entries):
            assert item.text == str(src["Text"]).replace("\r\n", "\n").strip()
            assert item.count == int(src["Count"])
            assert item.count >= 1
            assert item.reference == str(src.get("Reference", "")).replace("\r\n", "\n").strip()

    # Sleep adhkar include the exact 33 / 33 / 34 tasbih counts
    sleep_counts = [it.count for it in corpus.get_category("sleep").items]
    assert 33 in sleep_counts and 34 in sleep_counts


def test_adhkar_counting_resume_and_reset(tmp_path: Path):
    client, _ = _build_client(tmp_path)
    day = "2026-12-29"

    # Initial categories load
    r = client.get(f"/api/adhkar/categories?day={day}")
    assert r.status_code == 200
    payload = r.json()
    assert len(payload["categories"]) == 12
    assert payload["wird"]["morning_done"] is False
    assert payload["wird"]["evening_done"] is False
    assert payload["wird"]["streak_days"] == 0

    # Open morning adhkar and save mid-session progress (item 0 done 1/1, item 2 at 2/3, resume at index 2)
    cat_res = client.get(f"/api/adhkar/category/morning?day={day}")
    assert cat_res.status_code == 200
    cat_data = cat_res.json()
    assert cat_data["category"]["id"] == "morning"
    assert cat_data["category"]["items"][2]["count"] == 3

    save_res = client.put(
        "/api/adhkar/progress/morning",
        json={"day": day, "current_index": 2, "counts": {"0": 1, "1": 1, "2": 2, "99": 999}},
    )
    assert save_res.status_code == 200
    saved = save_res.json()["progress"]
    assert saved["current_index"] == 2
    assert saved["counts"]["0"] == 1
    assert saved["counts"]["2"] == 2
    assert "99" not in saved["counts"]
    assert saved["completed"] is False

    # Re-open morning adhkar -> must resume at index 2 with exact counts
    resume_res = client.get(f"/api/adhkar/category/morning?day={day}")
    assert resume_res.status_code == 200
    resumed = resume_res.json()["progress"]
    assert resumed["current_index"] == 2
    assert resumed["counts"]["2"] == 2

    # Categories list shows morning in_progress with 2 done items
    cats_after = client.get(f"/api/adhkar/categories?day={day}").json()["categories"]
    morning_summary = next(c for c in cats_after if c["id"] == "morning")
    assert morning_summary["in_progress"] is True
    assert morning_summary["completed"] is False
    assert morning_summary["done_items"] == 2

    # Complete all items in wudu (also tests clamping above max repeat count)
    corpus = get_adhkar_corpus()
    wudu_counts = {k: v + 10 for k, v in _complete_all_counts(corpus, "wudu").items()}
    comp_res = client.put(
        "/api/adhkar/progress/wudu",
        json={"day": day, "current_index": 3, "counts": wudu_counts},
    )
    assert comp_res.status_code == 200
    comp_prog = comp_res.json()["progress"]
    assert comp_prog["completed"] is True
    assert comp_prog["completed_at"] is not None
    # Clamped strictly to each item's authentic repeat count
    for it in corpus.get_category("wudu").items:
        assert comp_prog["counts"][str(it.index)] == it.count

    # Reset wudu progress
    reset_res = client.post("/api/adhkar/progress/wudu/reset", json={"day": day})
    assert reset_res.status_code == 200
    assert reset_res.json()["progress"]["completed"] is False
    assert reset_res.json()["progress"]["counts"] == {}
    assert reset_res.json()["progress"]["current_index"] == 0


def test_adhkar_daily_wird_and_streak_logic(tmp_path: Path):
    client, _ = _build_client(tmp_path)
    corpus = get_adhkar_corpus()
    morning_done = _complete_all_counts(corpus, "morning")
    evening_done = _complete_all_counts(corpus, "evening")

    # Day 1 (Dec 27): only morning done -> streak still 0
    client.put("/api/adhkar/progress/morning", json={"day": "2026-12-27", "current_index": 23, "counts": morning_done})
    w1 = client.get("/api/adhkar/wird?day=2026-12-27").json()
    assert w1["morning_done"] is True
    assert w1["evening_done"] is False
    assert w1["today_both_done"] is False
    assert w1["streak_days"] == 0

    # Day 1 evening done -> streak = 1
    client.put("/api/adhkar/progress/evening", json={"day": "2026-12-27", "current_index": 21, "counts": evening_done})
    w1b = client.get("/api/adhkar/wird?day=2026-12-27").json()
    assert w1b["today_both_done"] is True
    assert w1b["streak_days"] == 1

    # Day 2 (Dec 28) & Day 3 (Dec 29) both done -> streak = 3
    for d in ("2026-12-28", "2026-12-29"):
        client.put("/api/adhkar/progress/morning", json={"day": d, "current_index": 23, "counts": morning_done})
        client.put("/api/adhkar/progress/evening", json={"day": d, "current_index": 21, "counts": evening_done})
    w3 = client.get("/api/adhkar/wird?day=2026-12-29").json()
    assert w3["streak_days"] == 3
    assert w3["best_streak_days"] == 3
    assert w3["today_both_done"] is True

    # Day 4 (Dec 30) morning only: active streak stays 3 until day ends
    client.put("/api/adhkar/progress/morning", json={"day": "2026-12-30", "current_index": 23, "counts": morning_done})
    w4 = client.get("/api/adhkar/wird?day=2026-12-30").json()
    assert w4["morning_done"] is True
    assert w4["evening_done"] is False
    assert w4["streak_days"] == 3

    # Day 5 (Dec 31) with Day 4 incomplete -> streak resets to 0, best_streak_days preserved as 3
    w5 = client.get("/api/adhkar/wird?day=2026-12-31").json()
    assert w5["streak_days"] == 0
    assert w5["best_streak_days"] == 3


def test_adhkar_local_reminder_settings_and_ui_guarantees(tmp_path: Path):
    client, _ = _build_client(tmp_path)

    # Reminders must be OFF by default
    s = client.get("/api/settings").json()
    assert s["adhkar_reminders_enabled"] is False
    assert s["adhkar_morning_time"] == "06:00"
    assert s["adhkar_evening_time"] == "17:00"

    # Update local reminder times and enable
    upd = client.patch(
        "/api/settings",
        json={
            "adhkar_reminders_enabled": True,
            "adhkar_morning_time": "05:30",
            "adhkar_evening_time": "17:15",
        },
    )
    assert upd.status_code == 200
    u = upd.json()
    assert u["adhkar_reminders_enabled"] is True
    assert u["adhkar_morning_time"] == "05:30"
    assert u["adhkar_evening_time"] == "17:15"

    # Invalid time rejected cleanly
    bad = client.patch("/api/settings", json={"adhkar_morning_time": "25:99"})
    assert bad.status_code == 400

    # Health includes adhkar counts
    health = client.get("/api/health").json()
    assert health["adhkar_category_count"] == 12
    assert health["adhkar_item_count"] >= 150

    # HTML includes adhkar view, daily wird card, reminder settings, and zero vibration API calls
    html = client.get("/?view=adhkar&adhkar_cat=morning").text
    assert 'data-theme="light"' in html
    assert 'id="view-adhkar"' in html
    assert 'id="home-wird-card"' in html
    assert 'id="setting-adhkar-morning-reminder"' in html
    assert 'id="setting-adhkar-evening-reminder"' in html
    assert "أذكار الصباح" in html

    js_source = (PACKAGE_DIR / "static" / "app.js").read_text(encoding="utf-8")
    # Vibration is strictly opt-in for Electronic Tasbih only (never in adhkar)
    assert "tState.vibrate && navigator.vibrate" in js_source
