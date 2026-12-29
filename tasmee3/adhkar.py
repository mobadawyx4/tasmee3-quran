"""Offline Adhkar (أذكار) corpus loader backed verbatim by Hisn al-Muslim JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from tasmee3.config import ADHKAR_JSON


@dataclass(frozen=True)
class DhikrItem:
    """Single authentic dhikr entry preserved verbatim from Hisn al-Muslim."""

    id: str
    index: int
    chapter: str
    text: str
    count: int
    reference: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "index": self.index,
            "chapter": self.chapter,
            "text": self.text,
            "count": self.count,
            "reference": self.reference,
        }


@dataclass(frozen=True)
class AdhkarCategory:
    """Curated Hisn al-Muslim category grouping one or more verbatim chapters."""

    id: str
    title_ar: str
    subtitle_ar: str
    completion_ar: str
    icon: str
    is_daily_wird: bool
    chapters: tuple[str, ...]
    items: tuple[DhikrItem, ...]

    @property
    def item_count(self) -> int:
        return len(self.items)

    @property
    def total_repeats(self) -> int:
        return sum(it.count for it in self.items)

    def summary_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title_ar": self.title_ar,
            "subtitle_ar": self.subtitle_ar,
            "completion_ar": self.completion_ar,
            "icon": self.icon,
            "is_daily_wird": self.is_daily_wird,
            "item_count": self.item_count,
            "total_repeats": self.total_repeats,
        }

    def detail_dict(self) -> dict[str, Any]:
        data = self.summary_dict()
        data["chapters"] = list(self.chapters)
        data["items"] = [it.to_dict() for it in self.items]
        return data


# Ordered mapping of the 12 core Hisn al-Muslim categories to exact verbatim chapter keys
# in tasmee3/data/hisn-al-muslim.json (asellam/HisnElMuslim, MIT License).
CATEGORY_SPECS: tuple[dict[str, Any], ...] = (
    {
        "id": "morning",
        "title_ar": "أذكار الصباح",
        "subtitle_ar": "ورد الصباح من حصن المسلم",
        "completion_ar": "أكملت أذكار الصباح ✓",
        "icon": "sun",
        "is_daily_wird": True,
        "chapters": ("أَذْكَارُ الصَّبَاحِ",),
    },
    {
        "id": "evening",
        "title_ar": "أذكار المساء",
        "subtitle_ar": "ورد المساء من حصن المسلم",
        "completion_ar": "أكملت أذكار المساء ✓",
        "icon": "moon",
        "is_daily_wird": True,
        "chapters": ("أَذْكَارُ المَسَاءِ",),
    },
    {
        "id": "sleep",
        "title_ar": "أذكار النوم",
        "subtitle_ar": "الأذكار والتسبيح قبل النوم",
        "completion_ar": "أكملت أذكار النوم ✓",
        "icon": "stars",
        "is_daily_wird": False,
        "chapters": ("أَذْكَارُ النَّوْمِ",),
    },
    {
        "id": "waking",
        "title_ar": "أذكار الاستيقاظ",
        "subtitle_ar": "ما يُقال عند الاستيقاظ من النوم",
        "completion_ar": "أكملت أذكار الاستيقاظ ✓",
        "icon": "sunrise",
        "is_daily_wird": False,
        "chapters": ("أَذْكَارُ الِاسْتِيقَاظِ مِنَ النَّوْمِ",),
    },
    {
        "id": "after_prayer",
        "title_ar": "أذكار بعد الصلاة",
        "subtitle_ar": "الأذكار عقب السلام من الفريضة",
        "completion_ar": "أكملت أذكار بعد الصلاة ✓",
        "icon": "prayer",
        "is_daily_wird": False,
        "chapters": ("الأَذْكَارُ بَعْدَ السَّلَامِ مِنَ الصَّلَاةِ",),
    },
    {
        "id": "mosque_home_restroom",
        "title_ar": "المسجد والبيت والخلاء",
        "subtitle_ar": "أذكار الدخول والخروج اليومية",
        "completion_ar": "أكملت أذكار المسجد والبيت والخلاء ✓",
        "icon": "door",
        "is_daily_wird": False,
        "chapters": (
            "دُعَاءُ الذَّهَابِ إِلَى الـمَسْجِدِ",
            "دُعَاءُ دُخُولِ الـمَسْجِدِ",
            "دُعَاءُ الخُرُوجِ مِنَ الـمَسْجِدِ",
            "الذِّكْرُ عِنْدَ الخُرُوجِ مِنَ الـمَنْزِلِ",
            "الذِّكْرُ عِنْدَ دُخُولِ الـمَنْزِلِ",
            "دُعَاءُ دُخُولِ الخَلَاءِ",
            "دُعَاءُ الخُرُوجِ مِنَ الخَلَاءِ",
        ),
    },
    {
        "id": "travel",
        "title_ar": "أذكار السفر",
        "subtitle_ar": "دعاء الركوب والسفر والرجوع",
        "completion_ar": "أكملت أذكار السفر ✓",
        "icon": "compass",
        "is_daily_wird": False,
        "chapters": (
            "دُعَاءُ الرُّكُوبِ",
            "دُعَاءُ السَّفَرِ",
            "دُعَاءُ دُخُولِ القَرْيَةِ أَو البَلْدَةِ",
            "دُعَاءُ المُسَافِرِ لِلْمُقِيمِ",
            "دُعَاءُ المُقِيمِ لِلْمُسَافِرِ",
            "التَّكْبِيرُ وَالتَّسْبِيحُ فِي سَيْرِ السَّفَرِ",
            "دُعَاءُ المُسَافِرِ إِذَا أَسْحَرَ",
            "الدُّعَاءُ إِذَا نَزَلَ مَنْزِلًا فِي سَفَرٍ أَوْ غَيْرِهِ",
            "ذِكْرُ الرُّجُوعِ مِنَ السَّفَرِ",
        ),
    },
    {
        "id": "food",
        "title_ar": "أذكار الطعام",
        "subtitle_ar": "قبل الطعام وبعده وللضيف والصائم",
        "completion_ar": "أكملت أذكار الطعام ✓",
        "icon": "cup",
        "is_daily_wird": False,
        "chapters": (
            "الدُّعَاءُ قَبْلَ الطَّعَامِ",
            "الدُّعَاءُ عِنْدَ الفَرَاغِ مِنَ الطَّعَامِ",
            "دُعَاءُ الضَّيْفِ لِصَاحِبِ الطَّعَامِ",
            "الدُّعَاءُ لِمَنْ سَقَاهُ أَوْ إِذَا أَرَادَ ذَلِكَ",
            "الدُّعَاءُ عِنْدَ إِفْطَارِ الصَّائِمِ",
        ),
    },
    {
        "id": "wudu",
        "title_ar": "أذكار الوضوء",
        "subtitle_ar": "الذكر قبل الوضوء وبعد الفراغ منه",
        "completion_ar": "أكملت أذكار الوضوء ✓",
        "icon": "droplet",
        "is_daily_wird": False,
        "chapters": (
            "الذِّكْرُ قَبْلَ الوُضُوءِ",
            "الذِّكْرُ بَعْدَ الفَرَاغِ مِنَ الوُضُوءِ",
        ),
    },
    {
        "id": "distress",
        "title_ar": "أدعية الكرب والهم",
        "subtitle_ar": "دعاء الهم والحزن والكرب وقضاء الدين",
        "completion_ar": "أكملت أدعية الكرب والهم ✓",
        "icon": "heart",
        "is_daily_wird": False,
        "chapters": (
            "دُعَاءُ الهَمِّ والحُزْنِ",
            "دُعَاءُ الكَرْبِ",
            "دُعَاءُ قَضَاءِ الدَّيْنِ",
            "دُعاءُ مَنِ اسْتَصْعَبَ عَلَيْهِ أَمْرٌ",
            "الدُّعَاءُ حِينَمَا يَقَعُ مَا لَا يَرْضَاهُ أَوْ غُلِبَ عَلَى أَمْرِهِ",
        ),
    },
    {
        "id": "ruqyah",
        "title_ar": "الرقية الشرعية",
        "subtitle_ar": "التعوذات والدعاء للمريض ودفع الشر",
        "completion_ar": "أكملت أذكار الرقية الشرعية ✓",
        "icon": "shield",
        "is_daily_wird": False,
        "chapters": (
            "مَا يُعَوَّذُ بِهِ الأَوْلَادُ",
            "الدُّعَاءُ لِلْمَرِيضِ فِي عِيَادَتِهِ",
            "مَا يَقُولُ مَنْ أَحَسَّ وَجَعًا فِي جَسَدِهِ",
            "دُعَاءُ مَنْ خَشِيَ أَنْ يُصِيبَ شَيْئًا بِعَيْنِهِ",
            "دُعَاءُ الفَزَعِ فِي النَّوْمِ وَمَنْ بُلِيَ بِالوَحْشَةِ",
            "مَا يَقُولُ لِرَدِّ كَيْدِ مَرَدَةِ الشَّيَاطِينِ",
            "مَا يُقَالُ عِنْدَ الفَزَعِ",
        ),
    },
    {
        "id": "misc",
        "title_ar": "أذكار متنوعة",
        "subtitle_ar": "الاستغفار والتسبيح والصلاة على النبي وغيرها",
        "completion_ar": "أكملت الأذكار المتنوعة ✓",
        "icon": "sparkles",
        "is_daily_wird": False,
        "chapters": (
            "الاسْتِغْفَارُ وَالتَّوْبَةُ",
            "فَضْلُ التَّسْبِيحِ وَالتَّحْمِيدِ، وَالتَّهْلِيلِ، وَالتَّكْبِيرِ",
            "فَضْلُ الصَّلَاةِ عَلَى النَّبِيِّ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ",
            "كَفَّارَةُ المَجْلِسِ",
            "دُعَاءُ العُطَاسِ",
            "الدُّعَاءُ إِذَا نَزَلَ المَطَرُ",
            "دُعَاءُ رُؤْيَةِ الهِلَالِ",
            "دُعَاءُ دُخُولِ السُّوقِ",
            "دُعَاءُ صَلَاةِ الاسْتِخَارَةِ",
        ),
    },
)


class AdhkarCorpus:
    """Validated offline Adhkar corpus loaded verbatim from bundled Hisn al-Muslim JSON."""

    def __init__(self, json_path: Optional[Path] = None) -> None:
        self._path = json_path or ADHKAR_JSON
        if not self._path.exists():
            raise FileNotFoundError(
                f"Bundled Hisn al-Muslim adhkar file not found: {self._path}"
            )
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or len(raw) < 100:
            raise ValueError(
                f"Invalid Hisn al-Muslim dataset at {self._path}: expected full chapter map."
            )

        self._source_chapter_count = len(raw)
        self._categories: dict[str, AdhkarCategory] = {}
        self._ordered_ids: list[str] = []

        for spec in CATEGORY_SPECS:
            cat_id = spec["id"]
            items: list[DhikrItem] = []
            idx = 0
            for ch_key in spec["chapters"]:
                if ch_key not in raw:
                    raise ValueError(
                        f"Missing expected Hisn al-Muslim chapter {ch_key!r} for category {cat_id!r}."
                    )
                entries = raw[ch_key].get("Adhkar")
                if not isinstance(entries, list) or not entries:
                    raise ValueError(
                        f"Chapter {ch_key!r} in {self._path} contains no Adhkar entries."
                    )
                for entry in entries:
                    text = str(entry.get("Text", "")).replace("\r\n", "\n").strip()
                    count = entry.get("Count")
                    reference = str(entry.get("Reference", "")).replace("\r\n", "\n").strip()
                    if not text:
                        raise ValueError(f"Empty dhikr text in chapter {ch_key!r}.")
                    if not isinstance(count, int) or count < 1:
                        raise ValueError(
                            f"Invalid repeat count {count!r} in chapter {ch_key!r}."
                        )
                    items.append(
                        DhikrItem(
                            id=f"{cat_id}:{idx}",
                            index=idx,
                            chapter=ch_key,
                            text=text,
                            count=count,
                            reference=reference,
                        )
                    )
                    idx += 1

            if not items:
                raise ValueError(f"Category {cat_id!r} resolved to zero adhkar.")

            cat = AdhkarCategory(
                id=cat_id,
                title_ar=spec["title_ar"],
                subtitle_ar=spec["subtitle_ar"],
                completion_ar=spec["completion_ar"],
                icon=spec["icon"],
                is_daily_wird=bool(spec["is_daily_wird"]),
                chapters=tuple(spec["chapters"]),
                items=tuple(items),
            )
            self._categories[cat_id] = cat
            self._ordered_ids.append(cat_id)

    @property
    def category_count(self) -> int:
        return len(self._ordered_ids)

    @property
    def total_items(self) -> int:
        return sum(self._categories[cid].item_count for cid in self._ordered_ids)

    @property
    def source_chapter_count(self) -> int:
        return self._source_chapter_count

    def list_categories(self) -> list[dict[str, Any]]:
        return [self._categories[cid].summary_dict() for cid in self._ordered_ids]

    def get_category(self, category_id: str) -> AdhkarCategory:
        if category_id not in self._categories:
            raise ValueError(f"Unknown adhkar category: {category_id!r}")
        return self._categories[category_id]


@lru_cache(maxsize=1)
def get_adhkar_corpus() -> AdhkarCorpus:
    """Return the cached, strictly validated Hisn al-Muslim adhkar corpus."""
    return AdhkarCorpus()
