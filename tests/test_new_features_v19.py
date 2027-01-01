"""Tests for the 9 new Tasmee3 features."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.adhkar import get_adhkar_corpus
from tasmee3.api.app import create_app
from tasmee3.notifications import (
    ACTION_ADHKAR_AFTER_PRAYER,
    ACTION_ADHKAR_SLEEP,
    ID_ADHKAR_SLEEP,
    compute_notification_schedule,
)
from tasmee3.storage import LocalStorage

ROOT = Path(__file__).resolve().parent.parent
INDEX_HTML = ROOT / "tasmee3" / "static" / "index.html"
APP_JS = ROOT / "tasmee3" / "static" / "app.js"


def test_sleep_adhkar_reminder_opt_in_and_schedule(tmp_path: Path):
    storage = LocalStorage(tmp_path / "sleep.db")
    settings = storage.get_settings()
    assert settings["adhkar_sleep_reminder_enabled"] is False
    assert settings["adhkar_sleep_time"] == "22:30"

    updated = storage.update_settings(
        {"adhkar_sleep_reminder_enabled": True, "adhkar_sleep_time": "23:15"}
    )
    assert updated["adhkar_sleep_reminder_enabled"] is True
    assert updated["adhkar_sleep_time"] == "23:15"

    now = datetime(2026, 5, 1, 20, 0, tzinfo=timezone.utc)
    sched = compute_notification_schedule(updated, now=now)
    sleep_items = [r for r in sched if r.id == ID_ADHKAR_SLEEP]
    assert len(sleep_items) == 1
    assert sleep_items[0].action == ACTION_ADHKAR_SLEEP
    assert "أذكار النوم" in sleep_items[0].title


def test_after_prayer_adhkar_section_and_reminders(tmp_path: Path):
    corpus = get_adhkar_corpus()
    cat = corpus.get_category("after_prayer")
    assert cat.title_ar == "أذكار بعد الصلاة"
    assert cat.item_count >= 5

    storage = LocalStorage(tmp_path / "prayer.db")
    updated = storage.update_settings(
        {
            "adhkar_after_prayer_reminder_enabled": True,
            "adhkar_after_prayer_delay_minutes": 15,
            "prayer_city": "cairo",
        }
    )
    now = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
    sched = compute_notification_schedule(updated, now=now)
    after_prayer_items = [r for r in sched if r.action == ACTION_ADHKAR_AFTER_PRAYER]
    assert len(after_prayer_items) == 5
    for item in after_prayer_items:
        assert item.trigger_at_ms > int(now.timestamp() * 1000)


def test_settings_api_persists_sleep_and_after_prayer_reminders(tmp_path: Path):
    storage = LocalStorage(tmp_path / "api.db")
    app = create_app(storage=storage)
    client = TestClient(app)

    res = client.patch(
        "/api/settings",
        json={
            "adhkar_sleep_reminder_enabled": True,
            "adhkar_sleep_time": "22:45",
            "adhkar_after_prayer_reminder_enabled": True,
            "adhkar_after_prayer_delay_minutes": 20,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["adhkar_sleep_reminder_enabled"] is True
    assert data["adhkar_sleep_time"] == "22:45"
    assert data["adhkar_after_prayer_reminder_enabled"] is True
    assert data["adhkar_after_prayer_delay_minutes"] == 20


def test_frontend_contains_all_nine_features():
    html = INDEX_HTML.read_text(encoding="utf-8")
    js = APP_JS.read_text(encoding="utf-8")

    # 1. Live search
    assert "compositionupdate" in js
    # 2. Notification tap routing
    assert 'action === "adhkar_sleep"' in js
    assert 'action === "adhkar_after_prayer"' in js
    assert 'action === "friday_kahf"' in js
    assert 'action === "friday_salawat"' in js
    assert 'action === "quran_wird"' in js
    # 3. Friday home card
    assert 'id="home-friday-kahf-card"' in html
    assert "initFridayKahfCard" in js
    # 4. Free reading separate from wird
    assert "قراءة حرة" in html
    assert "الورد" in html
    assert 'state.quranReadMode !== "free"' in js
    # 5. Sleep adhkar reminder
    assert 'id="setting-adhkar-sleep-reminder"' in html
    # 6. Electronic tasbih
    assert 'id="view-tasbih"' in html
    assert 'id="tasbih-dhikr-select"' in html
    assert 'id="tasbih-lifetime-total"' in html
    # 7. Adhkar after prayer
    assert 'id="setting-adhkar-after-prayer-reminder"' in html
    assert 'id="btn-wird-after-prayer"' in html
    # 8. Minimal opening splash (logo + sadaqah jariyah only, no hadith text)
    assert 'id="hadith-splash-modal"' in html
    assert "هذا التطبيق صدقة جارية لي بعد مماتي" in html
    assert 'class="splash-logo' in html
    assert 'id="hadith-splash-text"' not in html
    # 8b. Authentic Hadiths top tab («أحاديث صحيحة»)
    assert 'id="btn-home-hadiths"' in html
    assert 'id="view-hadiths"' in html
    assert "أحاديث صحيحة" in html
    assert "initHadithsView" in js
    assert "btn-hadith-copy" in js
    assert "btn-hadith-share" in js
    # 9. Verify Qibla/compass is completely removed
    assert "qibla" not in html.lower()
    assert "qibla" not in js.lower()
    assert "قبلة" not in html
    assert "قبلة" not in js
