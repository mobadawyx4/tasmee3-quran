import datetime as dt
from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.prayer_times import CITY_PRESETS, METHODS, calculate_prayer_times
from tasmee3.storage import LocalStorage


def test_cairo_egypt_method_prayer_times_order():
    res = calculate_prayer_times(day=dt.date(2026, 6, 21), city="cairo", method="egypt")
    assert res["method"] == "egypt"
    assert res["city"] == "cairo"
    assert res["opt_in_only"] is True
    assert res["location_tracking"] is False
    t = res["times"]
    ordered = [t["fajr"], t["sunrise"], t["dhuhr"], t["asr"], t["maghrib"], t["isha"]]
    assert ordered == sorted(ordered)
    assert "03:" <= t["fajr"] <= "05:30"
    assert "11:30" <= t["dhuhr"] <= "13:30"
    assert "18:00" <= t["maghrib"] <= "20:00"


def test_all_methods_and_cities_offline():
    for m in METHODS:
        res = calculate_prayer_times(day=dt.date(2026, 12, 31), city="cairo", method=m)
        assert res["method"] == m
        assert len(res["times"]) == 6
    assert "cairo" in CITY_PRESETS
    assert "alexandria" in CITY_PRESETS


def test_api_prayer_times_endpoint(tmp_path: Path):
    storage = LocalStorage(tmp_path / "p.db")
    app = create_app(storage=storage)
    client = TestClient(app)
    r = client.get("/api/prayer-times?city=cairo&method=egypt")
    assert r.status_code == 200
    body = r.json()
    assert body["method"] == "egypt"
    assert body["location_tracking"] is False
    assert "fajr" in body["times"]
    assert "egypt" in body["methods"]
