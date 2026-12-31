"""Offline local astronomical prayer-time calculator (no GPS / no location tracking).

All times are calculated locally on-device from a manually selected city preset
or user-entered coordinates. Default calculation method is the Egyptian General
Authority of Survey ("egypt": Fajr 19.5°, Isha 17.5°).
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Any

METHODS: dict[str, dict[str, Any]] = {
    "egypt": {
        "id": "egypt",
        "name_ar": "الهيئة المصرية العامة للمساحة",
        "name_en": "Egyptian General Authority of Survey",
        "fajr_angle": 19.5,
        "isha_angle": 17.5,
        "isha_minutes": None,
    },
    "mwl": {
        "id": "mwl",
        "name_ar": "رابطة العالم الإسلامي",
        "name_en": "Muslim World League",
        "fajr_angle": 18.0,
        "isha_angle": 17.0,
        "isha_minutes": None,
    },
    "makkah": {
        "id": "makkah",
        "name_ar": "أم القرى (مكة المكرمة)",
        "name_en": "Umm al-Qura University, Makkah",
        "fajr_angle": 18.5,
        "isha_angle": None,
        "isha_minutes": 90,
    },
    "isna": {
        "id": "isna",
        "name_ar": "الجمعية الإسلامية لأمريكا الشمالية (ISNA)",
        "name_en": "ISNA",
        "fajr_angle": 15.0,
        "isha_angle": 15.0,
        "isha_minutes": None,
    },
    "karachi": {
        "id": "karachi",
        "name_ar": "جامعة العلوم الإسلامية بكراتشي",
        "name_en": "University of Islamic Sciences, Karachi",
        "fajr_angle": 18.0,
        "isha_angle": 18.0,
        "isha_minutes": None,
    },
}

CITY_PRESETS: dict[str, dict[str, Any]] = {
    "cairo": {"id": "cairo", "name_ar": "القاهرة", "lat": 30.0444, "lng": 31.2357, "tz": 2.0},
    "alexandria": {"id": "alexandria", "name_ar": "الإسكندرية", "lat": 31.2001, "lng": 29.9187, "tz": 2.0},
    "giza": {"id": "giza", "name_ar": "الجيزة", "lat": 30.0131, "lng": 31.2089, "tz": 2.0},
    "mansoura": {"id": "mansoura", "name_ar": "المنصورة", "lat": 31.0409, "lng": 31.3785, "tz": 2.0},
    "tanta": {"id": "tanta", "name_ar": "طنطا", "lat": 30.7865, "lng": 31.0004, "tz": 2.0},
    "aswan": {"id": "aswan", "name_ar": "أسوان", "lat": 24.0889, "lng": 32.8998, "tz": 2.0},
    "makkah": {"id": "makkah", "name_ar": "مكة المكرمة", "lat": 21.3891, "lng": 39.8579, "tz": 3.0},
    "madinah": {"id": "madinah", "name_ar": "المدينة المنورة", "lat": 24.5247, "lng": 39.5692, "tz": 3.0},
    "riyadh": {"id": "riyadh", "name_ar": "الرياض", "lat": 24.7136, "lng": 46.6753, "tz": 3.0},
    "amman": {"id": "amman", "name_ar": "عمّان", "lat": 31.9454, "lng": 35.9284, "tz": 3.0},
    "rabat": {"id": "rabat", "name_ar": "الرباط", "lat": 34.0209, "lng": -6.8416, "tz": 1.0},
}


def _d2r(deg: float) -> float:
    return math.radians(deg)


def _r2d(rad: float) -> float:
    return math.degrees(rad)


def _julian_day(year: int, month: int, day: int) -> float:
    if month <= 2:
        year -= 1
        month += 12
    a = math.floor(year / 100)
    b = 2 - a + math.floor(a / 4)
    return math.floor(365.25 * (year + 4716)) + math.floor(30.6001 * (month + 1)) + day + b - 1524.5


def _sun_position(jd: float) -> tuple[float, float]:
    d = jd - 2451545.0
    g = (357.529 + 0.98560028 * d) % 360.0
    q = (280.459 + 0.98564736 * d) % 360.0
    l = (q + 1.915 * math.sin(_d2r(g)) + 0.020 * math.sin(_d2r(2 * g))) % 360.0
    e = 23.439 - 0.00000036 * d
    ra = _r2d(math.atan2(math.cos(_d2r(e)) * math.sin(_d2r(l)), math.cos(_d2r(l)))) / 15.0
    ra = ra % 24.0
    decl = _r2d(math.asin(math.sin(_d2r(e)) * math.sin(_d2r(l))))
    eqt = q / 15.0 - ra
    if eqt > 12.0:
        eqt -= 24.0
    elif eqt < -12.0:
        eqt += 24.0
    return decl, eqt


def _hour_angle(lat: float, decl: float, angle: float) -> float:
    cos_ha = (
        -math.sin(_d2r(angle)) - math.sin(_d2r(lat)) * math.sin(_d2r(decl))
    ) / (math.cos(_d2r(lat)) * math.cos(_d2r(decl)))
    cos_ha = max(-1.0, min(1.0, cos_ha))
    return _r2d(math.acos(cos_ha)) / 15.0


def _fmt_hhmm(hours: float) -> str:
    h_mod = hours % 24.0
    total_min = int(round(h_mod * 60)) % (24 * 60)
    hh, mm = divmod(total_min, 60)
    return f"{hh:02d}:{mm:02d}"


def calculate_prayer_times(
    *,
    day: dt.date | None = None,
    city: str = "cairo",
    method: str = "egypt",
    lat: float | None = None,
    lng: float | None = None,
    tz: float | None = None,
    asr_factor: int = 1,
) -> dict[str, Any]:
    """Calculate local prayer times offline for a date, city/coords, and method."""
    target_day = day or dt.date.today()
    preset = CITY_PRESETS.get(city, CITY_PRESETS["cairo"])
    m = METHODS.get(method, METHODS["egypt"])

    use_lat = preset["lat"] if lat is None else float(lat)
    use_lng = preset["lng"] if lng is None else float(lng)
    use_tz = preset["tz"] if tz is None else float(tz)

    jd = _julian_day(target_day.year, target_day.month, target_day.day) - use_lng / (15.0 * 24.0)
    decl, eqt = _sun_position(jd + 0.5)

    dhuhr = 12.0 + use_tz - use_lng / 15.0 - eqt
    sunrise_ha = _hour_angle(use_lat, decl, 0.833)
    sunrise = dhuhr - sunrise_ha
    maghrib = dhuhr + sunrise_ha

    fajr = dhuhr - _hour_angle(use_lat, decl, float(m["fajr_angle"]))

    asr_alt = -_r2d(math.atan(1.0 / (asr_factor + math.tan(abs(_d2r(use_lat - decl))))))
    asr = dhuhr + _hour_angle(use_lat, decl, asr_alt)

    if m["isha_minutes"] is not None:
        isha = maghrib + float(m["isha_minutes"]) / 60.0
    else:
        isha = dhuhr + _hour_angle(use_lat, decl, float(m["isha_angle"]))

    return {
        "date": target_day.isoformat(),
        "city": preset["id"] if lat is None else "custom",
        "city_name_ar": preset["name_ar"] if lat is None else "موقع يدوي",
        "method": m["id"],
        "method_name_ar": m["name_ar"],
        "opt_in_only": True,
        "location_tracking": False,
        "times": {
            "fajr": _fmt_hhmm(fajr),
            "sunrise": _fmt_hhmm(sunrise),
            "dhuhr": _fmt_hhmm(dhuhr),
            "asr": _fmt_hhmm(asr),
            "maghrib": _fmt_hhmm(maghrib),
            "isha": _fmt_hhmm(isha),
        },
    }
