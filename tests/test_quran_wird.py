"""Tests for the Quran daily wird: Mushaf pages, bookmark, streak, khatmah, and API."""

from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.model_manager import ModelManager
from tasmee3.quran_text import load_quran_corpus
from tasmee3.storage import LocalStorage


def _build_client(tmp_path: Path) -> tuple[TestClient, LocalStorage]:
    db = LocalStorage(db_path=tmp_path / "test_quran.db")
    mm = ModelManager(model_path=tmp_path / "missing_model.bin")
    app = create_app(model_manager=mm, storage=db)
    return TestClient(app), db


def test_mushaf_page_metadata_and_boundaries():
    corpus = load_quran_corpus()
    assert corpus.page_count == 604
    assert corpus.juz_count == 30

    assert corpus.get_page_range(1) == ((1, 1), (1, 7))
    assert corpus.get_page_range(2) == ((2, 1), (2, 5))
    assert corpus.get_page_range(604) == ((112, 1), (114, 6))
    assert corpus.get_ayah_page(1, 1) == 1
    assert corpus.get_ayah_page(2, 255) == 42
    assert corpus.get_ayah_page(114, 6) == 604
    assert corpus.get_surah_start_page(1) == 1
    assert corpus.get_surah_start_page(2) == 2
    assert corpus.get_surah_start_page(114) == 604

    # Page 604 spans three short surahs (الإخلاص، الفلق، الناس)
    ayat = corpus.get_page_ayat(604)
    surahs_on_page = []
    for a in ayat:
        if not surahs_on_page or surahs_on_page[-1] != a.surah:
            surahs_on_page.append(a.surah)
    assert surahs_on_page == [112, 113, 114]
    assert ayat[0].surah == 112 and ayat[0].ayah == 1
    assert ayat[-1].surah == 114 and ayat[-1].ayah == 6

    # Every page is contiguous and covers all 6236 ayat exactly once
    all_pairs = []
    for p in range(1, 605):
        start, end = corpus.get_page_range(p)
        page_ayat = corpus.get_page_ayat(p)
        assert page_ayat
        assert (page_ayat[0].surah, page_ayat[0].ayah) == start
        assert (page_ayat[-1].surah, page_ayat[-1].ayah) == end
        all_pairs.extend((a.surah, a.ayah) for a in page_ayat)
    assert len(all_pairs) == 6236
    assert len(set(all_pairs)) == 6236

    juz_pages = corpus.list_juz_start_pages()
    assert len(juz_pages) == 30
    assert juz_pages == sorted(juz_pages)
    assert juz_pages[0] == 1
    assert juz_pages[-1] == 582

    # Pages 62, 121, 201, 502 straddle a juz boundary in the Madinah Mushaf
    for page_num in (62, 121, 201, 502):
        start, end = corpus.get_page_range(page_num)
        start_juz, _ = corpus.get_juz_and_page(*start)
        end_juz, _ = corpus.get_juz_and_page(*end)
        assert end_juz == start_juz + 1


def test_quran_wird_storage_streak_and_khatmah_math(tmp_path: Path):
    db = LocalStorage(db_path=tmp_path / "wird.db")
    day1 = "2026-12-29"
    day2 = "2026-12-30"
    day3 = "2026-12-31"
    day5 = "2027-01-02"

    s0 = db.get_quran_wird_status(day1)
    assert s0["settings"]["mode"] == "pages"
    assert s0["today"]["target_pages"] == 5
    assert s0["today"]["pages_read"] == 0
    assert s0["today"]["completed"] is False
    assert s0["streak_days"] == 0
    assert s0["bookmark"]["page"] == 1
    assert s0["bookmark"]["has_bookmark"] is False
    assert s0["khatmah"]["total_pages"] == 604
    assert s0["khatmah"]["pages_read"] == 0
    assert s0["khatmah"]["remaining_pages"] == 604
    assert s0["khatmah"]["percent"] == 0.0
    assert s0["khatmah"]["completed_count"] == 0

    # Day 1: 5 pages => goal met, streak 1, khatmah 5/604
    for p in range(1, 6):
        s = db.mark_quran_page_read(p, day1)
    assert s["today"]["pages"] == [1, 2, 3, 4, 5]
    assert s["today"]["pages_read"] == 5
    assert s["today"]["completed"] is True
    assert s["streak_days"] == 1
    assert s["best_streak_days"] == 1
    assert s["khatmah"]["pages_read"] == 5
    assert s["khatmah"]["remaining_pages"] == 599
    assert s["khatmah"]["percent"] == round(5 / 604 * 100, 1)
    assert s["khatmah"]["daily_pace"] == 5.0
    expected_days = math.ceil(599 / 5.0)
    assert s["khatmah"]["estimated_finish_date"] == (
        date.fromisoformat(day1) + timedelta(days=expected_days)
    ).isoformat()

    # Day 2: 3 pages => not complete yet, active streak still shows yesterday's 1
    for p in (6, 7, 8):
        s = db.mark_quran_page_read(p, day2)
    assert s["today"]["pages_read"] == 3
    assert s["today"]["completed"] is False
    assert s["streak_days"] == 1
    assert s["best_streak_days"] == 1
    assert s["khatmah"]["pages_read"] == 8

    # Complete day 2 with two more pages => streak 2
    for p in (9, 10):
        s = db.mark_quran_page_read(p, day2)
    assert s["today"]["pages_read"] == 5
    assert s["today"]["completed"] is True
    assert s["streak_days"] == 2
    assert s["best_streak_days"] == 2
    assert s["khatmah"]["pages_read"] == 10
    # Pace over 2 elapsed days = 5/day, same projected finish date as day 1
    assert s["khatmah"]["daily_pace"] == 5.0
    assert s["khatmah"]["estimated_finish_date"] == (
        date.fromisoformat(day1) + timedelta(days=expected_days)
    ).isoformat()

    # Skip day 3; complete day 5 => streak resets to 1, best remains 2
    for p in range(11, 16):
        s = db.mark_quran_page_read(p, day5)
    assert s["today"]["completed"] is True
    assert s["streak_days"] == 1
    assert s["best_streak_days"] == 2

    # Unmarking drops below target and revokes auto-completion
    s = db.mark_quran_page_read(11, day5, read=False)
    assert s["today"]["pages_read"] == 4
    assert s["today"]["completed"] is False
    assert s["streak_days"] == 0

    # Explicit "أكملت ورد اليوم" keeps a day complete even below the page goal
    s = db.complete_quran_day(day2)
    assert s["today"]["completed"] is True
    # Manual completion on day 2 already true; test explicit manual on day 3 below goal
    s = db.complete_quran_day(day3)
    assert s["today"]["pages_read"] == 0
    assert s["today"]["completed"] is True
    s = db.mark_quran_page_read(1, day3, read=False)
    assert s["today"]["completed"] is True

    # Khatmah mode target math: 30/60/90 days => 21/11/7 pages per day
    assert db.update_settings({"quran_wird_mode": "khatmah"})["quran_wird_mode"] == "khatmah"
    for days, expected_target in ((30, 21), (60, 11), (90, 7)):
        db.update_settings({"quran_khatmah_days": days})
        st = db.get_quran_wird_status(day1)
        assert st["today"]["target_pages"] == expected_target
        assert st["khatmah"]["target_pages"] == expected_target
        assert st["khatmah"]["goal_days"] == days


def test_quran_wird_api_pages_bookmark_read_complete_and_boot(tmp_path: Path):
    client, db = _build_client(tmp_path)
    day1 = "2026-12-29"

    # Page payloads
    p1 = client.get("/api/quran/page/1").json()
    assert p1["page"] == 1 and p1["juz"] == 1 and p1["juz_end"] == 1
    assert len(p1["surahs"]) == 1
    assert p1["surahs"][0]["surah"] == 1
    assert [a["ayah"] for a in p1["surahs"][0]["ayat"]] == list(range(1, 8))
    assert p1["surahs"][0]["show_bismillah"] is False

    p604 = client.get("/api/quran/page/604").json()
    assert [g["surah"] for g in p604["surahs"]] == [112, 113, 114]
    assert p604["juz"] == 30 and p604["juz_end"] == 30
    assert all(g["show_bismillah"] for g in p604["surahs"])
    assert p604["surahs"][-1]["ayat"][-1] == {
        "surah": 114,
        "ayah": 6,
        "text": p604["surahs"][-1]["ayat"][-1]["text"],
    }
    assert client.get("/api/quran/page/605").status_code == 404

    # Initial wird
    w0 = client.get(f"/api/quran/wird?day={day1}").json()
    assert w0["bookmark"]["page"] == 1
    assert w0["page_count"] == 604
    assert len(w0["juz_start_pages"]) == 30
    assert w0["juz_start_pages"][0] == {"juz": 1, "page": 1}
    assert w0["juz_start_pages"][-1] == {"juz": 30, "page": 582}

    # Save exact bookmark (page + surah + ayah)
    bm = client.post(
        "/api/quran/bookmark",
        json={"page": 2, "surah": 2, "ayah": 1, "day": day1},
    )
    assert bm.status_code == 200
    saved = bm.json()["bookmark"]
    assert saved["page"] == 2
    assert saved["surah"] == 2 and saved["ayah"] == 1
    assert saved["surah_name_ar"] == "البقرة"
    assert saved["juz"] == 1
    assert bm.json()["wird"]["bookmark"]["ayah"] == 1

    # Reopen status restores exact bookmark
    w1 = client.get(f"/api/quran/wird?day={day1}").json()
    assert w1["bookmark"]["page"] == 2
    assert w1["bookmark"]["surah"] == 2 and w1["bookmark"]["ayah"] == 1
    assert w1["bookmark"]["has_bookmark"] is True

    # Reject ayah that does not belong to the supplied page
    bad_bm = client.post("/api/quran/bookmark", json={"page": 1, "surah": 2, "ayah": 1})
    assert bad_bm.status_code == 400

    # Bookmark with only page defaults to page start
    bm_start = client.post("/api/quran/bookmark", json={"page": 3, "day": day1})
    assert bm_start.status_code == 200
    assert bm_start.json()["bookmark"]["surah"] == 2
    assert bm_start.json()["bookmark"]["ayah"] == 6

    # Marking page 1 read advances bookmark to page 2 start (2:1)
    r1 = client.post("/api/quran/read", json={"page": 1, "day": day1}).json()
    assert r1["today"]["pages"] == [1]
    assert r1["today"]["pages_read"] == 1
    assert r1["today"]["completed"] is False
    assert r1["bookmark"]["page"] == 2
    assert r1["bookmark"]["surah"] == 2 and r1["bookmark"]["ayah"] == 1

    # Marking page 2 read advances bookmark to page 3 start (2:6)
    r2 = client.post("/api/quran/read", json={"page": 2, "day": day1}).json()
    assert r2["today"]["pages"] == [1, 2]
    assert r2["bookmark"]["page"] == 3
    assert r2["bookmark"]["surah"] == 2 and r2["bookmark"]["ayah"] == 6

    # Unmarking page 1 keeps bookmark where it was
    r3 = client.post("/api/quran/read", json={"page": 1, "day": day1, "read": False}).json()
    assert r3["today"]["pages"] == [2]
    assert r3["bookmark"]["page"] == 3

    # Explicit completion with a page marks the page read and the day complete
    comp = client.post("/api/quran/complete", json={"day": day1, "page": 3}).json()
    assert comp["today"]["pages"] == [2, 3]
    assert comp["today"]["completed"] is True
    assert comp["streak_days"] == 1
    assert comp["bookmark"]["page"] == 4
    assert comp["bookmark"]["surah"] == 2 and comp["bookmark"]["ayah"] == 17

    # Boot payload includes quran wird, bookmark page, and initial page data when view=quran
    html = client.get(f"/?view=quran&day={day1}").text
    assert '"initial_view": "quran"' in html
    assert '"initial_quran_page": 4' in html
    assert '"initial_quran_page_data": {' in html
    assert '"quran_wird": {' in html
    assert '"surah_name_ar": "البقرة"' in html

    # Cannot start a new khatmah before finishing the current one
    conflict = client.post("/api/quran/khatmah/new", json={"day": day1})
    assert conflict.status_code == 409

    # Simulate completing all 604 pages via storage, then start a new khatmah
    for p in range(1, 605):
        db.mark_quran_page_read(p, "2026-12-30")
    done = client.get("/api/quran/wird?day=2026-12-30").json()
    assert done["khatmah"]["pages_read"] == 604
    assert done["khatmah"]["percent"] == 100.0
    assert done["khatmah"]["remaining_pages"] == 0
    assert done["khatmah"]["completed"] is True
    assert done["khatmah"]["estimated_finish_date"] == "2026-12-30"

    new_k = client.post(
        "/api/quran/khatmah/new",
        json={"day": "2026-12-31", "goal_days": 60},
    )
    assert new_k.status_code == 200
    nk = new_k.json()
    assert nk["khatmah"]["pages_read"] == 0
    assert nk["khatmah"]["remaining_pages"] == 604
    assert nk["khatmah"]["goal_days"] == 60
    assert nk["khatmah"]["target_pages"] == 11
    assert nk["khatmah"]["completed"] is False
    assert nk["khatmah"]["completed_count"] == 1
    assert nk["bookmark"]["page"] == 1 and nk["bookmark"]["surah"] == 1
    assert nk["settings"]["khatmah_days"] == 60


def test_quran_wird_settings_validation_and_reminder_defaults(tmp_path: Path):
    client, _ = _build_client(tmp_path)

    s = client.get("/api/settings").json()
    assert s["quran_wird_mode"] == "pages"
    assert s["quran_daily_goal_pages"] == 5
    assert s["quran_khatmah_days"] == 30
    assert s["quran_reminder_enabled"] is False
    assert s["quran_reminder_time"] == "18:00"

    ok = client.patch(
        "/api/settings",
        json={
            "quran_wird_mode": "khatmah",
            "quran_daily_goal_pages": 7,
            "quran_khatmah_days": 90,
            "quran_reminder_enabled": True,
            "quran_reminder_time": "20:15",
        },
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["quran_wird_mode"] == "khatmah"
    assert data["quran_daily_goal_pages"] == 7
    assert data["quran_khatmah_days"] == 90
    assert data["quran_reminder_enabled"] is True
    assert data["quran_reminder_time"] == "20:15"

    for payload in (
        {"quran_wird_mode": "monthly"},
        {"quran_daily_goal_pages": 0},
        {"quran_daily_goal_pages": 700},
        {"quran_khatmah_days": 45},
        {"quran_reminder_time": "25:00"},
    ):
        bad = client.patch("/api/settings", json=payload)
        assert bad.status_code == 400, payload
