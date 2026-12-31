"""Loader and strict integrity validator for the bundled Tanzil Uthmani Quran text."""

from __future__ import annotations

from bisect import bisect_right
import re
import xml.etree.ElementTree as ET

_QURAN_ANNOTATION_RE = re.compile(r"[\u06D6-\u06ED]+")


def strip_quran_annotation_marks(text: str) -> str:
    """Strip U+06D6-U+06ED Quranic annotation/waqf marks while preserving all tashkeel."""
    return " ".join(_QURAN_ANNOTATION_RE.sub("", text).split())
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from tasmee3.config import QURAN_METADATA_XML, QURAN_UTHMANI_XML

EXPECTED_SURAH_COUNT = 114
EXPECTED_AYAH_COUNT = 6236


class QuranDataIntegrityError(RuntimeError):
    """Raised when bundled Quran text fails 114-surah / 6236-ayah integrity verification."""


@dataclass(frozen=True)
class Ayah:
    surah: int
    ayah: int
    text: str
    bismillah: Optional[str] = None


@dataclass(frozen=True)
class Surah:
    number: int
    name_ar: str
    tname: str
    ename: str
    revelation_type: str
    ayah_count: int
    ayat: tuple[Ayah, ...]


class QuranCorpus:
    """In-memory verified Quran corpus loaded from Tanzil XML files."""

    def __init__(
        self,
        surahs: list[Surah],
        juz_starts: Optional[list[tuple[int, int, int]]] = None,
        page_starts: Optional[list[tuple[int, int, int]]] = None,
    ) -> None:
        self._surahs: tuple[Surah, ...] = tuple(surahs)
        self._by_number: dict[int, Surah] = {s.number: s for s in self._surahs}
        # Sorted boundary tuples ((surah, ayah), index) for fast binary search
        self._juz_keys: list[tuple[int, int]] = [(s, a) for s, a, _ in (juz_starts or [])]
        self._juz_vals: list[int] = [idx for _, _, idx in (juz_starts or [])]
        self._page_keys: list[tuple[int, int]] = [(s, a) for s, a, _ in (page_starts or [])]
        self._page_vals: list[int] = [idx for _, _, idx in (page_starts or [])]
        self._page_starts: dict[int, tuple[int, int]] = {
            page_idx: key for page_idx, key in zip(self._page_vals, self._page_keys)
        }
        self._validate()

    def _validate(self) -> None:
        if len(self._surahs) != EXPECTED_SURAH_COUNT:
            raise QuranDataIntegrityError(
                f"Expected {EXPECTED_SURAH_COUNT} surahs, found {len(self._surahs)}."
            )
        expected_numbers = list(range(1, EXPECTED_SURAH_COUNT + 1))
        actual_numbers = [s.number for s in self._surahs]
        if actual_numbers != expected_numbers:
            raise QuranDataIntegrityError(
                "Surah numbering is non-contiguous or incomplete (expected 1..114)."
            )

        total_ayat = 0
        for surah in self._surahs:
            if len(surah.ayat) != surah.ayah_count:
                raise QuranDataIntegrityError(
                    f"Surah {surah.number} ({surah.name_ar}): metadata says {surah.ayah_count} ayat, "
                    f"found {len(surah.ayat)}."
                )
            expected_ayah_nums = list(range(1, surah.ayah_count + 1))
            actual_ayah_nums = [a.ayah for a in surah.ayat]
            if actual_ayah_nums != expected_ayah_nums:
                raise QuranDataIntegrityError(
                    f"Surah {surah.number}: ayah numbering is incomplete."
                )
            for ayah in surah.ayat:
                if not ayah.text or not ayah.text.strip():
                    raise QuranDataIntegrityError(
                        f"Empty ayah text at {surah.number}:{ayah.ayah}."
                    )
            total_ayat += len(surah.ayat)

        if total_ayat != EXPECTED_AYAH_COUNT:
            raise QuranDataIntegrityError(
                f"Expected {EXPECTED_AYAH_COUNT} total ayat, found {total_ayat}."
            )

    @property
    def surah_count(self) -> int:
        return len(self._surahs)

    @property
    def total_ayah_count(self) -> int:
        return sum(s.ayah_count for s in self._surahs)

    @property
    def page_count(self) -> int:
        return len(self._page_vals)

    @property
    def juz_count(self) -> int:
        return len(self._juz_vals)

    def list_surahs(self) -> list[dict]:
        out: list[dict] = []
        for s in self._surahs:
            start_juz, start_page = self.get_juz_and_page(s.number, 1)
            out.append(
                {
                    "number": s.number,
                    "name_ar": s.name_ar,
                    "tname": s.tname,
                    "ename": s.ename,
                    "revelation_type": s.revelation_type,
                    "ayah_count": s.ayah_count,
                    "start_juz": start_juz,
                    "start_page": start_page,
                }
            )
        return out

    def get_surah(self, surah_number: int) -> Surah:
        if surah_number not in self._by_number:
            raise ValueError(f"Invalid surah number: {surah_number} (must be 1..114).")
        return self._by_number[surah_number]

    def get_ayat(self, surah_number: int, start_ayah: int, end_ayah: int) -> list[Ayah]:
        surah = self.get_surah(surah_number)
        if start_ayah < 1 or end_ayah < start_ayah or end_ayah > surah.ayah_count:
            raise ValueError(
                f"Invalid ayah range {start_ayah}-{end_ayah} for surah {surah_number} "
                f"(valid: 1..{surah.ayah_count})."
            )
        return list(surah.ayat[start_ayah - 1 : end_ayah])

    def get_juz_and_page(self, surah_number: int, ayah_number: int) -> tuple[Optional[int], Optional[int]]:
        """Return (juz_number, mushaf_page_number) for a given (surah, ayah) from Tanzil metadata."""
        key = (surah_number, ayah_number)
        juz: Optional[int] = None
        if self._juz_keys:
            pos = bisect_right(self._juz_keys, key) - 1
            if pos >= 0:
                juz = self._juz_vals[pos]
        page: Optional[int] = None
        if self._page_keys:
            pos = bisect_right(self._page_keys, key) - 1
            if pos >= 0:
                page = self._page_vals[pos]
        return juz, page

    def get_surah_start_page(self, surah_number: int) -> int:
        """Return the Madinah Mushaf page where the given surah begins."""
        self.get_surah(surah_number)
        _, page = self.get_juz_and_page(surah_number, 1)
        if page is None:
            raise ValueError("Mushaf page metadata is not available.")
        return page

    def _previous_ayah(self, surah_number: int, ayah_number: int) -> tuple[int, int]:
        if ayah_number > 1:
            return surah_number, ayah_number - 1
        if surah_number <= 1:
            raise ValueError("No ayah precedes 1:1.")
        prev_surah = self._by_number[surah_number - 1]
        return prev_surah.number, prev_surah.ayah_count

    def get_page_range(self, page_number: int) -> tuple[tuple[int, int], tuple[int, int]]:
        """Return inclusive ((start_surah, start_ayah), (end_surah, end_ayah)) for a Mushaf page."""
        if page_number not in self._page_starts:
            raise ValueError(
                f"Invalid Mushaf page number: {page_number} (must be 1..{self.page_count})."
            )
        start = self._page_starts[page_number]
        next_start = self._page_starts.get(page_number + 1)
        if next_start is not None:
            end = self._previous_ayah(*next_start)
        else:
            last_surah = self._surahs[-1]
            end = (last_surah.number, last_surah.ayah_count)
        return start, end

    def get_ayah_page(self, surah_number: int, ayah_number: int) -> int:
        """Return the Madinah Mushaf page containing a specific ayah."""
        self.get_ayat(surah_number, ayah_number, ayah_number)
        _, page = self.get_juz_and_page(surah_number, ayah_number)
        if page is None:
            raise ValueError("Mushaf page metadata is not available.")
        return page

    def get_page_ayat(self, page_number: int) -> list[Ayah]:
        """Return every ayah printed on a Madinah Mushaf page in reading order."""
        start, end = self.get_page_range(page_number)
        start_surah, start_ayah = start
        end_surah, end_ayah = end
        out: list[Ayah] = []
        for surah_num in range(start_surah, end_surah + 1):
            surah = self.get_surah(surah_num)
            a_start = start_ayah if surah_num == start_surah else 1
            a_end = end_ayah if surah_num == end_surah else surah.ayah_count
            out.extend(surah.ayat[a_start - 1 : a_end])
        return out

    def list_juz_start_pages(self) -> list[int]:
        """Return the Mushaf start page for each juz (index 0 = Juz 1)."""
        pairs = sorted(
            (idx, key) for key, idx in zip(self._juz_keys, self._juz_vals)
        )
        pages: list[int] = []
        for _, key in pairs:
            _, page = self.get_juz_and_page(*key)
            if page is None:
                raise ValueError("Mushaf page metadata is not available.")
            pages.append(page)
        return pages


def load_quran_corpus(
    uthmani_xml_path: Path = QURAN_UTHMANI_XML,
    metadata_xml_path: Path = QURAN_METADATA_XML,
) -> QuranCorpus:
    """Parse Tanzil Uthmani XML + metadata XML and strictly verify 114 surahs / 6236 ayat."""
    if not uthmani_xml_path.exists():
        raise QuranDataIntegrityError(
            f"Missing required Quran text file: {uthmani_xml_path}"
        )
    if not metadata_xml_path.exists():
        raise QuranDataIntegrityError(
            f"Missing required Quran metadata file: {metadata_xml_path}"
        )

    # Parse metadata XML for English/transliterated names & expected counts
    meta_tree = ET.parse(metadata_xml_path)
    meta_root = meta_tree.getroot()
    meta_by_index: dict[int, dict[str, str]] = {}
    suras_elem = meta_root.find("suras")
    if suras_elem is None:
        raise QuranDataIntegrityError("Invalid quran-data.xml: missing <suras> element.")
    for sura_el in suras_elem.findall("sura"):
        idx = int(sura_el.attrib["index"])
        meta_by_index[idx] = {
            "name": sura_el.attrib["name"],
            "tname": sura_el.attrib.get("tname", ""),
            "ename": sura_el.attrib.get("ename", ""),
            "type": sura_el.attrib.get("type", ""),
            "ayas": sura_el.attrib["ayas"],
        }

    juz_starts: list[tuple[int, int, int]] = []
    juzs_elem = meta_root.find("juzs")
    if juzs_elem is not None:
        for juz_el in juzs_elem.findall("juz"):
            juz_starts.append(
                (int(juz_el.attrib["sura"]), int(juz_el.attrib["aya"]), int(juz_el.attrib["index"]))
            )
        juz_starts.sort(key=lambda t: (t[0], t[1]))

    page_starts: list[tuple[int, int, int]] = []
    pages_elem = meta_root.find("pages")
    if pages_elem is not None:
        for page_el in pages_elem.findall("page"):
            page_starts.append(
                (int(page_el.attrib["sura"]), int(page_el.attrib["aya"]), int(page_el.attrib["index"]))
            )
        page_starts.sort(key=lambda t: (t[0], t[1]))

    # Parse Uthmani text XML
    text_tree = ET.parse(uthmani_xml_path)
    text_root = text_tree.getroot()
    surahs: list[Surah] = []
    for sura_el in text_root.findall("sura"):
        idx = int(sura_el.attrib["index"])
        meta = meta_by_index.get(idx)
        if meta is None:
            raise QuranDataIntegrityError(
                f"Surah {idx} present in text XML but missing from metadata XML."
            )
        ayat: list[Ayah] = []
        for aya_el in sura_el.findall("aya"):
            aya_idx = int(aya_el.attrib["index"])
            aya_text = aya_el.attrib["text"]
            bismillah = aya_el.attrib.get("bismillah")
            ayat.append(
                Ayah(surah=idx, ayah=aya_idx, text=aya_text, bismillah=bismillah)
            )
        surahs.append(
            Surah(
                number=idx,
                name_ar=sura_el.attrib.get("name", meta["name"]),
                tname=meta["tname"],
                ename=meta["ename"],
                revelation_type=meta["type"],
                ayah_count=int(meta["ayas"]),
                ayat=tuple(ayat),
            )
        )

    return QuranCorpus(surahs, juz_starts=juz_starts, page_starts=page_starts)


_cached_corpus: Optional[QuranCorpus] = None


def get_quran_corpus() -> QuranCorpus:
    """Return a cached, integrity-verified QuranCorpus instance."""
    global _cached_corpus
    if _cached_corpus is None:
        _cached_corpus = load_quran_corpus()
    return _cached_corpus
