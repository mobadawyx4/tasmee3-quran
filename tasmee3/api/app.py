"""FastAPI local backend serving the Tasmee3 Arabic RTL UI and offline recitation API."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import anyio
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tasmee3 import __version__
from tasmee3.adhkar import AdhkarCorpus, get_adhkar_corpus
from tasmee3.asr import QuranTranscriber, TranscribedWord
from tasmee3.audio import AudioProcessingError, is_ffmpeg_available, load_audio_bytes_float32
from tasmee3.config import (
    AUDIO_SAMPLE_RATE,
    GOLDEN_LICENSES_DIR,
    PACKAGE_DIR,
    get_recitation_cache_dir,
    get_saved_recordings_dir,
)
from tasmee3.engine.compare import compare_recitation
from tasmee3.engine.live import LiveSessionManager
from tasmee3.engine.normalize import tokenize_reference_ayat
from tasmee3.engine.similar_verse import SimilarVerseIndex, get_similar_verse_index
from tasmee3.model_manager import ModelManager
from tasmee3.quran_text import QuranCorpus, get_quran_corpus
from tasmee3.storage import LocalStorage
from tasmee3.tafsir import TafsirStore

STATIC_DIR = PACKAGE_DIR / "static"


class CachedStaticFiles(StaticFiles):
    """StaticFiles with explicit cache headers (ETag/Last-Modified are built in)."""

    async def get_response(self, path: str, scope) -> object:
        response = await super().get_response(path, scope)
        cache_control = "public, max-age=86400"
        # Versioned asset URLs (e.g. /static/app.js?v=...) can be cached forever.
        if b"v=" in scope.get("query_string", b""):
            cache_control = "public, max-age=31536000, immutable"
        elif path.startswith("fonts/"):
            cache_control = "public, max-age=604800"
        response.headers.setdefault("Cache-Control", cache_control)
        return response


class SettingsPatch(BaseModel):
    mode: Optional[str] = None
    alert_sensitivity: Optional[str] = None
    reciter: Optional[str] = None
    mic_gain: Optional[float] = None
    mic_calibrated: Optional[bool] = None
    confidence_threshold: Optional[float] = None
    hide_text_default: Optional[bool] = None
    save_recordings: Optional[bool] = None
    live_alert_sound: Optional[bool] = None
    tasmee_mode: Optional[str] = None
    online_consent: Optional[bool] = None
    adhkar_reminders_enabled: Optional[bool] = None
    adhkar_morning_reminder_enabled: Optional[bool] = None
    adhkar_evening_reminder_enabled: Optional[bool] = None
    adhkar_morning_time: Optional[str] = None
    adhkar_evening_time: Optional[str] = None
    quran_wird_mode: Optional[str] = None
    quran_daily_goal_pages: Optional[int] = None
    quran_khatmah_days: Optional[int] = None
    quran_reminder_enabled: Optional[bool] = None
    quran_reminder_time: Optional[str] = None
    quran_followup_enabled: Optional[bool] = None
    quran_followup_delay_hours: Optional[int] = None


class FalseAlarmReportIn(BaseModel):
    surah: int = Field(..., ge=1, le=114)
    ayah: int = Field(..., ge=1)
    expected_word: str
    heard_phonemes: str = ""
    strictness_mode: str = "normal"
    alert_sensitivity: str = "calm"
    confidence: Optional[float] = None


class MicCalibrationIn(BaseModel):
    rms_db: float = Field(..., ge=-90.0, le=0.0)
    noise_floor_db: float = Field(-60.0, ge=-90.0, le=0.0)
    peak_db: float = Field(-6.0, ge=-90.0, le=0.0)


class AdhkarProgressPatch(BaseModel):
    day: Optional[str] = None
    current_index: int = Field(0, ge=0)
    counts: dict[str, int] = Field(default_factory=dict)


class AdhkarResetRequest(BaseModel):
    day: Optional[str] = None


class QuranBookmarkRequest(BaseModel):
    page: int = Field(..., ge=1, le=604)
    surah: Optional[int] = Field(None, ge=1, le=114)
    ayah: Optional[int] = Field(None, ge=1)
    day: Optional[str] = None


class QuranReadRequest(BaseModel):
    page: int = Field(..., ge=1, le=604)
    day: Optional[str] = None
    read: bool = True


class QuranCompleteRequest(BaseModel):
    day: Optional[str] = None
    page: Optional[int] = Field(None, ge=1, le=604)


class QuranKhatmahNewRequest(BaseModel):
    day: Optional[str] = None
    goal_days: Optional[int] = None


class QuranFavoriteRequest(BaseModel):
    surah: int = Field(..., ge=1, le=114)
    ayah: int = Field(..., ge=1)
    favorite: bool = True


class QuranNoteRequest(BaseModel):
    surah: int = Field(..., ge=1, le=114)
    ayah: int = Field(..., ge=1)
    note: str = Field("", max_length=4000)


class LiveStartRequest(BaseModel):
    surah: int = Field(..., ge=1, le=114)
    start_ayah: int = Field(..., ge=1)
    end_ayah: int = Field(..., ge=1)
    mode: Optional[str] = None
    start_word_offset: int = Field(0, ge=0)
    online_mode: bool = False


class LiveWordIn(BaseModel):
    text: str
    confidence: Optional[float] = None
    min_token_prob: Optional[float] = None
    token_count: Optional[int] = None


class LiveWordsRequest(BaseModel):
    words: list[LiveWordIn] = Field(default_factory=list)
    duration_seconds: float = 0.0
    latency_ms: float = 0.0
    ends_mid_speech: bool = False
    provider: Optional[str] = "groq"



def _ensure_fallback_golden_session(sess: Any, asr: Any) -> bool:
    """Attach a Golden stream rebased at the session's current pointer for offline fallback."""
    if sess.has_golden_session():
        return True
    if not hasattr(asr, "create_golden_session"):
        return False
    pointer = max(0, min(int(sess.pointer), len(sess.slots)))
    if pointer >= len(sess.slots):
        return False
    gsess = asr.create_golden_session(
        sess.ayat,
        mode=sess.mode,
        start_word_offset=sess.start_word_offset + pointer,
    )
    sess.attach_golden_session(gsess, slot_base=pointer)
    # From this point the shared slots (not the rebased Golden report) are the source
    # of truth for finish/reporting, so hints/skips + online words all stay included.
    sess.external_words_ingested = True
    return True

def create_app(
    *,
    corpus: Optional[QuranCorpus] = None,
    adhkar_corpus: Optional[AdhkarCorpus] = None,
    model_manager: Optional[ModelManager] = None,
    transcriber: Optional[QuranTranscriber] = None,
    storage: Optional[LocalStorage] = None,
) -> FastAPI:
    """Create and configure the Tasmee3 FastAPI application."""
    # Strict startup verification: fails loudly if Quran text or bundled Adhkar data is invalid
    quran = corpus or get_quran_corpus()
    adhkar = adhkar_corpus or get_adhkar_corpus()
    mm = model_manager or ModelManager()
    asr = transcriber or QuranTranscriber(model_path=mm.model_path)
    db = storage or LocalStorage()
    live_manager = LiveSessionManager()

    # The similar-verse index scans all 6,236 ayat (~0.5-0.7s). Build it lazily
    # only when a report actually has enough errors to need slip detection, so
    # app startup and clean recitations stay fast.
    similar_index_cache: list[SimilarVerseIndex] = []

    def _get_similar_index() -> SimilarVerseIndex:
        if not similar_index_cache:
            similar_index_cache.append(get_similar_verse_index(quran))
        return similar_index_cache[0]

    def _detect_similar_verse_slip(
        expected_ayat: list,
        transcribed_text: str,
        report_score: float,
        word_error_count: int,
    ) -> Optional[dict[str, Any]]:
        if word_error_count < 2 or report_score >= 88.0:
            return None
        return _get_similar_index().detect_slip(
            expected_ayat=expected_ayat,
            transcribed_text=transcribed_text,
            report_score=report_score,
            word_error_count=word_error_count,
        )

    def _build_adhkar_categories_payload(day_date: Optional[str] = None) -> dict[str, Any]:
        day_progress = db.get_adhkar_day_progress(day_date)
        wird = db.get_adhkar_wird_status(day_date)
        categories_out: list[dict[str, Any]] = []
        for cat_summary in adhkar.list_categories():
            cat_id = cat_summary["id"]
            cat_obj = adhkar.get_category(cat_id)
            prog = day_progress.get(cat_id)
            done_items = 0
            if prog:
                for it in cat_obj.items:
                    if prog["counts"].get(str(it.index), 0) >= it.count:
                        done_items += 1
            categories_out.append(
                {
                    **cat_summary,
                    "done_items": done_items,
                    "current_index": prog["current_index"] if prog else 0,
                    "completed": bool(prog["completed"]) if prog else False,
                    "in_progress": bool(prog and not prog["completed"] and (done_items > 0 or any(v > 0 for v in prog["counts"].values()))),
                }
            )
        return {
            "day_date": wird["day_date"],
            "categories": categories_out,
            "wird": wird,
        }

    def _enrich_mistakes(data: dict[str, Any]) -> dict[str, Any]:
        for g in data.get("groups", []):
            try:
                ayat_obj = quran.get_ayat(g["surah"], g["ayah"], g["ayah"])
                g["ayah_text"] = ayat_obj[0].text
            except ValueError:
                g["ayah_text"] = ""
        return data

    def _enrich_quran_bookmark(bookmark: dict[str, Any]) -> dict[str, Any]:
        out = dict(bookmark)
        try:
            surah_obj = quran.get_surah(int(out["surah"]))
            juz, page = quran.get_juz_and_page(int(out["surah"]), int(out["ayah"]))
            out["surah_name_ar"] = surah_obj.name_ar
            out["juz"] = juz
            if page is not None:
                out["page"] = page
        except (ValueError, KeyError, TypeError):
            out.setdefault("surah_name_ar", "")
            out.setdefault("juz", None)
        return out

    def _enrich_quran_wird(data: dict[str, Any]) -> dict[str, Any]:
        data["bookmark"] = _enrich_quran_bookmark(data.get("bookmark", {}))
        data["juz_start_pages"] = [
            {"juz": idx + 1, "page": page_num}
            for idx, page_num in enumerate(quran.list_juz_start_pages())
        ]
        data["page_count"] = quran.page_count
        data["juz_count"] = quran.juz_count
        return data

    def _build_quran_wird_payload(day_date: Optional[str] = None) -> dict[str, Any]:
        return _enrich_quran_wird(db.get_quran_wird_status(day_date))

    @lru_cache(maxsize=640)
    def _build_quran_page_payload(page_number: int) -> dict[str, Any]:
        if page_number < 1 or page_number > quran.page_count:
            raise ValueError(f"Invalid Mushaf page: {page_number}.")
        start, end = quran.get_page_range(page_number)
        start_surah, start_ayah = start
        end_surah, end_ayah = end
        surah_groups: list[dict[str, Any]] = []
        for surah_num in range(start_surah, end_surah + 1):
            surah_obj = quran.get_surah(surah_num)
            a_start = start_ayah if surah_num == start_surah else 1
            a_end = end_ayah if surah_num == end_surah else surah_obj.ayah_count
            ayat = quran.get_ayat(surah_num, a_start, a_end)
            show_bismillah = bool(a_start == 1 and surah_num != 1 and surah_num != 9 and ayat[0].bismillah)
            surah_groups.append(
                {
                    "surah": surah_num,
                    "name_ar": surah_obj.name_ar,
                    "ayah_count": surah_obj.ayah_count,
                    "start_ayah": a_start,
                    "end_ayah": a_end,
                    "show_bismillah": show_bismillah,
                    "bismillah": ayat[0].bismillah if show_bismillah else None,
                    "ayat": [
                        {"surah": a.surah, "ayah": a.ayah, "text": a.text}
                        for a in ayat
                    ],
                }
            )
        juz_start, _ = quran.get_juz_and_page(start_surah, start_ayah)
        juz_end, _ = quran.get_juz_and_page(end_surah, end_ayah)
        return {
            "page": page_number,
            "page_count": quran.page_count,
            "juz": juz_start,
            "juz_end": juz_end,
            "start": {"surah": start_surah, "ayah": start_ayah},
            "end": {"surah": end_surah, "ayah": end_ayah},
            "surahs": surah_groups,
        }

    def _advance_bookmark_after_read(page_number: int) -> dict[str, Any]:
        if page_number < quran.page_count:
            next_start, _ = quran.get_page_range(page_number + 1)
            return db.set_quran_bookmark(page_number + 1, next_start[0], next_start[1])
        last_surah = quran.get_surah(114)
        last_ayah = last_surah.ayat[-1]
        return db.set_quran_bookmark(quran.page_count, 114, last_ayah.ayah)

    app = FastAPI(
        title="Tasmee3 (سمّع)",
        description="Offline Quran recitation checker (words & possible diacritics only).",
        version=__version__,
    )
    app.add_middleware(GZipMiddleware, minimum_size=512, compresslevel=6)

    if STATIC_DIR.exists():
        app.mount("/static", CachedStaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/favicon.ico", include_in_schema=False)
    def serve_favicon():
        ico = STATIC_DIR / "brand" / "favicon.ico"
        if not ico.exists():
            raise HTTPException(status_code=404, detail="Favicon not found.")
        return FileResponse(
            ico,
            media_type="image/x-icon",
            headers={"Cache-Control": "public, max-age=604800"},
        )

    surahs_payload: dict[str, Any] = {"surahs": quran.list_surahs()}
    index_template: Optional[str] = None

    def _asset_url(rel_path: str) -> str:
        asset = STATIC_DIR / rel_path
        try:
            stat = asset.stat()
            digest = hashlib.sha1(f"{rel_path}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()[:10]
            return f"/static/{rel_path}?v={digest}"
        except OSError:
            return f"/static/{rel_path}"

    def _get_index_template() -> Optional[str]:
        nonlocal index_template
        index_file = STATIC_DIR / "index.html"
        if index_template is None:
            if not index_file.exists():
                return None
            index_source = index_file.read_text(encoding="utf-8")
            index_template = index_source.replace(
                'href="/static/styles.css"', f'href="{_asset_url("styles.css")}"'
            ).replace(
                'src="/static/app.js"', f'src="{_asset_url("app.js")}"'
            )
        return index_template

    def _serialize_ayat_words(ayat_list: list, start_word_offset: int = 0) -> list[dict[str, Any]]:
        refs = tokenize_reference_ayat(ayat_list)
        if start_word_offset > 0 and start_word_offset < len(refs):
            refs = refs[start_word_offset:]
        return [
            {
                "index": idx,
                "text": rw.text,
                "surah": rw.surah,
                "ayah": rw.ayah,
                "word_index_in_ayah": rw.word_index_in_ayah,
                "is_ayah_end": rw.is_ayah_end,
            }
            for idx, rw in enumerate(refs)
        ]

    @lru_cache(maxsize=512)
    def _build_ayat_payload(
        surah_num: int,
        start_ayah: int,
        end_ayah: int,
        start_word_offset: int = 0,
    ) -> dict[str, Any]:
        surah_obj = quran.get_surah(surah_num)
        ayat = quran.get_ayat(surah_num, start_ayah, end_ayah)
        juz, page = quran.get_juz_and_page(surah_num, start_ayah)
        end_juz, end_page = quran.get_juz_and_page(surah_num, end_ayah)
        return {
            "surah": surah_obj.number,
            "name_ar": surah_obj.name_ar,
            "tname": surah_obj.tname,
            "ename": surah_obj.ename,
            "revelation_type": surah_obj.revelation_type,
            "ayah_count": surah_obj.ayah_count,
            "start_ayah": start_ayah,
            "end_ayah": end_ayah,
            "juz": juz,
            "end_juz": end_juz,
            "page": page,
            "end_page": end_page,
            "has_optional_basmala": bool(
                start_ayah == 1 and surah_num != 1 and surah_num != 9 and ayat[0].bismillah
            ),
            "bismillah": ayat[0].bismillah if start_ayah == 1 else None,
            "ayat": [
                {"surah": a.surah, "ayah": a.ayah, "text": a.text}
                for a in ayat
            ],
            "words": _serialize_ayat_words(ayat, start_word_offset),
        }

    @app.get("/", include_in_schema=False)
    def serve_index(
        session: Optional[int] = Query(None, ge=1),
        live_session: Optional[str] = Query(None),
        tab: Optional[str] = Query(None),
        view: Optional[str] = Query(None),
        adhkar_cat: Optional[str] = Query(None),
        day: Optional[str] = Query(None),
        page: Optional[int] = Query(None, ge=1, le=604),
        surah: Optional[int] = Query(None, ge=1, le=114),
        start_ayah: Optional[int] = Query(None, ge=1),
        end_ayah: Optional[int] = Query(None, ge=1),
    ):
        template = _get_index_template()
        if template is None:
            raise HTTPException(status_code=404, detail="Frontend assets not found.")
        html = template

        # Determine initial view: home by default unless direct link targets reader/session/live/tab
        resolved_view = "home"
        if view in ("home", "reader", "adhkar", "quran", "mistakes", "history", "settings"):
            resolved_view = view
        elif adhkar_cat:
            resolved_view = "adhkar"
        elif tab in ("adhkar", "quran", "mistakes", "history", "settings"):
            resolved_view = tab
        elif page is not None:
            resolved_view = "quran"
        elif tab == "recite" or session is not None or live_session is not None or surah is not None:
            resolved_view = "reader"

        init_s = surah or 1
        s_obj_init = quran.get_surah(init_s)
        init_start = min(max(1, start_ayah or 1), s_obj_init.ayah_count)
        default_end = min(s_obj_init.ayah_count, init_start + 6) if surah and end_ayah is None else (end_ayah or s_obj_init.ayah_count)
        init_end = min(max(init_start, default_end), s_obj_init.ayah_count)

        try:
            adhkar_boot = _build_adhkar_categories_payload(day)
        except ValueError:
            adhkar_boot = _build_adhkar_categories_payload(None)

        try:
            quran_wird_boot = _build_quran_wird_payload(day)
        except ValueError:
            quran_wird_boot = _build_quran_wird_payload(None)

        initial_quran_page = page or int(quran_wird_boot["bookmark"].get("page") or 1)
        initial_quran_page_data = None
        if resolved_view == "quran":
            try:
                initial_quran_page_data = _build_quran_page_payload(initial_quran_page)
            except ValueError:
                initial_quran_page = 1
                initial_quran_page_data = _build_quran_page_payload(1)

        initial_adhkar_detail = None
        if adhkar_cat:
            try:
                c_obj = adhkar.get_category(adhkar_cat)
                initial_adhkar_detail = {
                    "category": c_obj.detail_dict(),
                    "progress": db.get_adhkar_category_progress(adhkar_cat, adhkar_boot["day_date"]),
                    "wird": adhkar_boot["wird"],
                }
            except ValueError:
                initial_adhkar_detail = None

        boot: dict[str, Any] = {
            "surahs": quran.list_surahs(),
            "settings": db.get_settings(),
            "model_status": mm.get_status(),
            "initial_view": resolved_view,
            "initial_tab": resolved_view,
            "mistakes": _enrich_mistakes(db.list_mistakes_grouped()),
            "history": db.list_sessions(limit=50),
            "adhkar": adhkar_boot,
            "initial_adhkar_detail": initial_adhkar_detail,
            "quran_wird": quran_wird_boot,
            "initial_quran_page": initial_quran_page,
            "initial_quran_page_data": initial_quran_page_data,
            "initial_ayat": _build_ayat_payload(init_s, init_start, init_end),
            "session": db.get_session(session) if session is not None else None,
            "live_session": None,
        }
        if boot["session"] is not None:
            s_num = int(boot["session"]["surah"])
            s_start = int(boot["session"]["start_ayah"])
            s_end = int(boot["session"]["end_ayah"])
            boot["initial_ayat"] = _build_ayat_payload(s_num, s_start, s_end)
            boot["initial_view"] = "reader"
        elif live_session:
            ls = live_manager.get(live_session)
            if ls is not None:
                boot["live_session"] = {
                    "live_session_id": ls.session_id,
                    "surah": ls.surah,
                    "surah_name_ar": ls.surah_name_ar,
                    "start_ayah": ls.start_ayah,
                    "end_ayah": ls.end_ayah,
                    "mode": ls.mode,
                    "state": ls.snapshot().to_dict(),
                }
                boot["initial_ayat"] = _build_ayat_payload(
                    ls.surah, ls.start_ayah, ls.end_ayah, ls.start_word_offset
                )
                boot["initial_view"] = "reader"
        safe_json = json.dumps(boot, ensure_ascii=False).replace("</", "<\\/")
        boot_tag = f"<script>window.__TASMEE3_BOOT__ = {safe_json};</script>"
        html = html.replace("<!-- __BOOT_DATA__ -->", boot_tag, 1)
        return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "surah_count": quran.surah_count,
            "total_ayah_count": quran.total_ayah_count,
            "page_count": quran.page_count,
            "juz_count": quran.juz_count,
            "adhkar_category_count": adhkar.category_count,
            "adhkar_item_count": adhkar.total_items,
            "ffmpeg_available": is_ffmpeg_available(),
            "model_status": mm.get_status()["status"],
        }

    @app.get("/api/surahs")
    def list_surahs() -> dict[str, Any]:
        return surahs_payload

    @app.get("/api/ayat")
    def get_ayat(
        surah: int = Query(..., ge=1, le=114),
        start: int = Query(..., ge=1),
        end: int = Query(..., ge=1),
        start_word_offset: int = Query(0, ge=0),
    ) -> dict[str, Any]:
        try:
            return _build_ayat_payload(surah, start, end, start_word_offset)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="نطاق السورة أو الآيات غير صالح. يرجى التأكد من رقم السورة وبداية ونهاية الآيات.",
            ) from exc

    @app.get("/api/model/status")
    def model_status() -> dict[str, Any]:
        return mm.get_status()

    @app.post("/api/model/download")
    def start_model_download() -> dict[str, Any]:
        return mm.start_background_download()

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        return db.get_settings()

    @app.patch("/api/settings")
    def patch_settings(patch: SettingsPatch) -> dict[str, Any]:
        updates = patch.model_dump(exclude_none=True)
        try:
            return db.update_settings(updates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="قيمة الإعداد غير صالحة.") from exc

    @app.post("/api/check")
    async def check_recitation(
        audio: UploadFile = File(...),
        surah: int = Form(..., ge=1, le=114),
        start_ayah: int = Form(..., ge=1),
        end_ayah: int = Form(..., ge=1),
        mode: Optional[str] = Form(None),
        save_recording: Optional[bool] = Form(None),
        start_word_offset: int = Form(0),
    ) -> dict[str, Any]:
        if not mm.is_ready():
            raise HTTPException(
                status_code=503,
                detail="نموذج التعرف على الصوت غير محمّل بعد. يرجى تحميل النموذج أولاً.",
            )

        try:
            surah_obj = quran.get_surah(surah)
            ayat = quran.get_ayat(surah, start_ayah, end_ayah)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="نطاق السورة أو الآيات غير صالح.",
            ) from exc

        settings = db.get_settings()
        effective_mode = mode if mode in ("light", "normal", "strict") else settings["mode"]
        effective_threshold = float(settings["confidence_threshold"])
        should_save = (
            bool(save_recording)
            if save_recording is not None
            else bool(settings["save_recordings"])
        )

        raw_bytes = await audio.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="الملف الصوتي فارغ.")
        if len(raw_bytes) > 50 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="حجم التسجيل الصوتي كبير جداً (الحد الأقصى 50 ميجابايت).")

        suffix = Path(audio.filename or "recording.wav").suffix or ".wav"
        try:
            audio_samples = await anyio.to_thread.run_sync(
                lambda: load_audio_bytes_float32(raw_bytes, suffix=suffix)
            )
        except AudioProcessingError as exc:
            raise HTTPException(
                status_code=400,
                detail="تعذر قراءة الملف الصوتي. تأكد من أن الملف بصيغة صوتية صالحة (WAV/MP3/OGG/M4A).",
            ) from exc

        # Grade via Golden Quran engine (with all 5 mitigations) when supported,
        # or fall back to word-level compare_recitation for mock/stub test transcribers.
        if hasattr(asr, "check_passage"):
            report, transcription = await anyio.to_thread.run_sync(
                lambda: asr.check_passage(
                    audio_samples,
                    ayat,
                    mode=effective_mode,
                    confidence_threshold=effective_threshold,
                    start_word_offset=max(0, int(start_word_offset)),
                    similar_index_getter=_get_similar_index,
                )
            )
            report_dict = report.to_dict()
            if report_dict.get("similar_verse_slip") is None:
                err_cnt = (
                    report.counts["missing"]
                    + report.counts["substituted"]
                    + report.counts["extra"]
                )
                report_dict["similar_verse_slip"] = _detect_similar_verse_slip(
                    ayat,
                    report.transcribed_text,
                    report.score,
                    err_cnt,
                )
        else:
            # Strictly blind transcription on worker thread (never blocks event loop!)
            transcription = await anyio.to_thread.run_sync(asr.transcribe_array, audio_samples)

            report = compare_recitation(
                ayat,
                list(transcription.words),
                mode=effective_mode,
                confidence_threshold=effective_threshold,
                start_word_offset=max(0, int(start_word_offset)),
            )
            report_dict = report.to_dict()

            # Feature 5: Similar-verse slip detection (only when clearly confident)
            err_cnt = (
                report.counts["missing"]
                + report.counts["substituted"]
                + report.counts["extra"]
            )
            report_dict["similar_verse_slip"] = _detect_similar_verse_slip(
                ayat,
                report.transcribed_text,
                report.score,
                err_cnt,
            )

        saved_audio_path: Optional[str] = None
        if should_save:
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            out_dir = get_saved_recordings_dir()
            dest = out_dir / f"s{surah:03d}_a{start_ayah:03d}-{end_ayah:03d}_{ts}{suffix}"
            dest.write_bytes(raw_bytes)
            saved_audio_path = str(dest)

        payload = {
            "report": report_dict,
            "surah_name_ar": surah_obj.name_ar,
            "transcription": transcription.to_dict(),
            "audio_deleted": not should_save,
        }

        session_id = db.save_session(
            surah=surah,
            surah_name_ar=surah_obj.name_ar,
            start_ayah=start_ayah,
            end_ayah=end_ayah,
            mode=effective_mode,
            score=report.score,
            counts=report.counts,
            duration_seconds=transcription.duration_seconds,
            raw_transcription=transcription.raw_text,
            result_payload=payload,
            saved_audio_path=saved_audio_path,
        )
        db.record_mistakes(
            surah=surah,
            surah_name_ar=surah_obj.name_ar,
            word_diffs=report_dict["words"],
        )
        payload["session_id"] = session_id
        return payload

    # ---------- Live Recitation Mode Endpoints (الوضع المباشر) ----------
    @app.post("/api/live/start")
    def live_start(req: LiveStartRequest) -> dict[str, Any]:
        if not mm.is_ready():
            raise HTTPException(
                status_code=503,
                detail="نموذج التعرف على الصوت غير محمّل بعد. يرجى تحميل النموذج أولاً.",
            )
        try:
            surah_obj = quran.get_surah(req.surah)
            ayat = quran.get_ayat(req.surah, req.start_ayah, req.end_ayah)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="نطاق السورة أو الآيات غير صالح.",
            ) from exc

        settings = db.get_settings()
        if req.online_mode and not settings.get("online_consent"):
            raise HTTPException(
                status_code=403,
                detail="يلزم الموافقة الصريحة على إرسال الصوت للتسميع عبر الإنترنت من الإعدادات أولاً.",
            )
        effective_mode = req.mode if req.mode in ("light", "normal", "strict") else settings["mode"]
        effective_threshold = float(settings["confidence_threshold"])

        sess = live_manager.create(
            ayat=ayat,
            surah_name_ar=surah_obj.name_ar,
            mode=effective_mode,
            confidence_threshold=effective_threshold,
            start_word_offset=req.start_word_offset,
        )
        sess.online_mode = bool(req.online_mode)
        if not sess.online_mode and hasattr(asr, "create_golden_session"):
            gsess = asr.create_golden_session(
                ayat,
                mode=effective_mode,
                start_word_offset=req.start_word_offset,
            )
            sess.attach_golden_session(gsess)
        return {
            "live_session_id": sess.session_id,
            "surah": sess.surah,
            "surah_name_ar": sess.surah_name_ar,
            "start_ayah": sess.start_ayah,
            "end_ayah": sess.end_ayah,
            "mode": sess.mode,
            "online_mode": bool(sess.online_mode),
            "state": sess.snapshot().to_dict(),
        }

    @app.get("/api/live/{live_session_id}")
    def live_get_state(live_session_id: str) -> dict[str, Any]:
        sess = live_manager.get(live_session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="جلسة الوضع المباشر غير موجودة أو انتهت.")
        return {
            "live_session_id": sess.session_id,
            "surah": sess.surah,
            "surah_name_ar": sess.surah_name_ar,
            "start_ayah": sess.start_ayah,
            "end_ayah": sess.end_ayah,
            "mode": sess.mode,
            "online_mode": bool(sess.online_mode),
            "state": sess.snapshot().to_dict(),
        }

    @app.post("/api/live/{live_session_id}/chunk")
    async def live_process_chunk(
        live_session_id: str,
        audio: UploadFile = File(...),
        overlap_seconds: float = Form(0.0),
        ends_mid_speech: bool = Form(False),
    ) -> dict[str, Any]:
        sess = live_manager.get(live_session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="جلسة الوضع المباشر غير موجودة أو انتهت.")
        if sess.finished:
            raise HTTPException(status_code=409, detail="انتهت جلسة الوضع المباشر بالفعل.")

        raw_bytes = await audio.read()
        if not raw_bytes:
            return {
                "live_session_id": live_session_id,
                "state": sess.snapshot().to_dict(),
                "chunk_duration_seconds": 0.0,
            }
        if len(raw_bytes) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="المقطع الصوتي أكبر من الحد المسموح.")

        suffix = Path(audio.filename or "chunk.wav").suffix or ".wav"
        t0 = time.perf_counter()
        try:
            audio_samples = await anyio.to_thread.run_sync(
                lambda: load_audio_bytes_float32(raw_bytes, suffix=suffix)
            )
        except AudioProcessingError as exc:
            raise HTTPException(
                status_code=400,
                detail="تعذر قراءة المقطع الصوتي. سيستمر التسجيل بشكل طبيعي.",
            ) from exc

        safe_overlap = max(0.0, min(2.0, float(overlap_seconds)))

        # Online mode may fall back to offline mid-session. Start a fresh Golden stream
        # at the current pointer so already-recognized online words are never replayed.
        if (sess.online_mode or sess.external_words_ingested) and not sess.has_golden_session():
            if not _ensure_fallback_golden_session(sess, asr):
                return {
                    "live_session_id": live_session_id,
                    "state": sess.snapshot().to_dict(),
                    "chunk_duration_seconds": 0.0,
                    "fallback_unavailable": True,
                }

        if sess.has_golden_session():
            if getattr(sess._golden_session, "is_async", False):
                outcome = await sess.process_golden_audio_chunk_async(
                    audio_samples,
                    overlap_seconds=safe_overlap,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                )
            else:
                outcome = await anyio.to_thread.run_sync(
                    lambda: sess.process_golden_audio_chunk(
                        audio_samples,
                        overlap_seconds=safe_overlap,
                        latency_ms=(time.perf_counter() - t0) * 1000.0,
                    )
                )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            outcome.latency_ms = latency_ms
            return {
                "live_session_id": live_session_id,
                "state": outcome.to_dict(),
                "chunk_duration_seconds": round(len(audio_samples) / float(AUDIO_SAMPLE_RATE), 2),
            }

        # Keep non-overlapping samples in RAM only for final reconciliation (wiped on finish/cancel)
        sess.append_audio_samples(audio_samples, overlap_seconds=safe_overlap)

        # If the previous chunk was force-cut mid-speech, transcribe a continuous suffix
        # of the in-memory audio instead of the isolated chunk so long-madd words (e.g.
        # الضَّالِّينَ) have enough preceding context and are not truncated/hallucinated.
        is_recovery = bool(sess.awaiting_recovery)
        recognition_audio = audio_samples
        if is_recovery:
            recent_audio = sess.get_recent_audio(12.0)
            if recent_audio is not None and len(recent_audio) > 0:
                recognition_audio = recent_audio

        # Strictly blind transcription on worker thread (never blocks event loop or recording!)
        transcription = await anyio.to_thread.run_sync(asr.transcribe_array, recognition_audio)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        new_audio_seconds = max(
            0.0, len(audio_samples) / float(AUDIO_SAMPLE_RATE) - safe_overlap
        )

        outcome = sess.process_chunk_words(
            list(transcription.words),
            duration_seconds=new_audio_seconds,
            latency_ms=latency_ms,
            ends_mid_speech=ends_mid_speech,
            is_recovery=is_recovery,
        )
        return {
            "live_session_id": live_session_id,
            "state": outcome.to_dict(),
            "chunk_duration_seconds": transcription.duration_seconds,
        }

    @app.post("/api/live/{live_session_id}/words")
    def live_process_words(
        live_session_id: str,
        req: LiveWordsRequest,
    ) -> dict[str, Any]:
        """Ingest externally (online) transcribed words into the same live engine.

        The frontend sends larger audio windows to the free online ASR provider and
        forwards its word output here. All confirmation/beep/forgiveness/report rules
        remain identical to the offline path.
        """
        sess = live_manager.get(live_session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="جلسة الوضع المباشر غير موجودة أو انتهت.")
        if sess.finished:
            raise HTTPException(status_code=409, detail="انتهت جلسة الوضع المباشر بالفعل.")

        sess.external_words_ingested = True
        words: list[TranscribedWord] = []
        for item in req.words:
            text = str(item.text or "").strip()
            if not text:
                continue
            conf = item.confidence
            if conf is None:
                conf = 0.9
            conf = max(0.0, min(1.0, float(conf)))
            mtp = item.min_token_prob
            mtp = conf if mtp is None else max(0.0, min(1.0, float(mtp)))
            tcount = item.token_count if item.token_count and item.token_count > 0 else max(1, len(text.split()))
            words.append(
                TranscribedWord(
                    text=text,
                    confidence=conf,
                    min_token_prob=mtp,
                    token_count=int(tcount),
                )
            )

        outcome = sess.process_chunk_words(
            words,
            duration_seconds=max(0.0, float(req.duration_seconds)),
            latency_ms=max(0.0, float(req.latency_ms)),
            ends_mid_speech=bool(req.ends_mid_speech),
        )
        return {
            "live_session_id": live_session_id,
            "state": outcome.to_dict(),
            "word_count": len(words),
            "provider": req.provider or "online",
        }

    @app.post("/api/live/{live_session_id}/hint")
    def live_hint_word(live_session_id: str) -> dict[str, Any]:
        sess = live_manager.get(live_session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="جلسة الوضع المباشر غير موجودة أو انتهت.")
        if sess.finished:
            raise HTTPException(status_code=409, detail="انتهت جلسة الوضع المباشر بالفعل.")
        outcome, hinted_word = sess.hint_current_word()
        return {
            "live_session_id": live_session_id,
            "state": outcome.to_dict(),
            "hinted_word": hinted_word,
        }

    @app.post("/api/live/{live_session_id}/skip")
    def live_skip_word(live_session_id: str) -> dict[str, Any]:
        sess = live_manager.get(live_session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="جلسة الوضع المباشر غير موجودة أو انتهت.")
        if sess.finished:
            raise HTTPException(status_code=409, detail="انتهت جلسة الوضع المباشر بالفعل.")
        outcome = sess.skip_current_word()
        return {
            "live_session_id": live_session_id,
            "state": outcome.to_dict(),
        }

    @app.patch("/api/live/{live_session_id}/mode")
    def live_update_mode(live_session_id: str, patch: SettingsPatch) -> dict[str, Any]:
        sess = live_manager.get(live_session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="جلسة الوضع المباشر غير موجودة أو انتهت.")
        if patch.mode not in ("light", "normal", "strict"):
            raise HTTPException(status_code=400, detail="مستوى الصرامة غير صالح.")
        outcome = sess.set_mode(patch.mode)
        return {"live_session_id": live_session_id, "state": outcome.to_dict()}

    @app.delete("/api/live/{live_session_id}")
    def live_cancel(live_session_id: str) -> dict[str, Any]:
        sess = live_manager.pop(live_session_id)
        if sess is not None:
            sess.clear_audio_buffer()
        return {"cancelled": True}

    @app.post("/api/live/{live_session_id}/finish")
    async def live_finish(live_session_id: str) -> dict[str, Any]:
        sess = live_manager.pop(live_session_id)
        if sess is None:
            raise HTTPException(status_code=404, detail="جلسة الوضع المباشر غير موجودة أو انتهت.")

        if sess.external_words_ingested:
            # Online words (plus any offline Golden fallback words) live in the shared
            # slots. End a fallback stream if present, then build the report from slots
            # so the final report matches what the live session showed.
            fallback_alerts: list[dict[str, Any]] = []
            try:
                if sess.has_golden_session():
                    if getattr(sess._golden_session, "is_async", False):
                        fallback_alerts = await sess.end_golden_fallback_async()
                    else:
                        fallback_alerts = await anyio.to_thread.run_sync(sess.end_golden_fallback)
            finally:
                sess.clear_audio_buffer()
            final_alerts = list(fallback_alerts) + sess.collect_final_missing_alerts()
            report = sess.finalize_report()
            report_dict = report.to_dict()
            err_cnt = (
                report.counts["missing"]
                + report.counts["substituted"]
                + report.counts["extra"]
            )
            report_dict["similar_verse_slip"] = _detect_similar_verse_slip(
                sess.ayat,
                report.transcribed_text,
                report.score,
                err_cnt,
            )
        elif sess.has_golden_session():
            try:
                if getattr(sess._golden_session, "is_async", False):
                    report, final_alerts = await sess.finish_golden_session_async(
                        similar_index=_get_similar_index()
                    )
                else:
                    report, final_alerts = await anyio.to_thread.run_sync(
                        lambda: sess.finish_golden_session(similar_index=_get_similar_index())
                    )
            finally:
                sess.clear_audio_buffer()
            report_dict = report.to_dict()
            if report_dict.get("similar_verse_slip") is None:
                err_cnt = (
                    report.counts["missing"]
                    + report.counts["substituted"]
                    + report.counts["extra"]
                )
                report_dict["similar_verse_slip"] = _detect_similar_verse_slip(
                    sess.ayat,
                    report.transcribed_text,
                    report.score,
                    err_cnt,
                )
        else:
            try:
                # Reconcile any suspicious missing/substituted words against the unbroken full
                # recording's blind transcription before finalizing, then wipe audio immediately.
                full_audio = sess.get_full_audio_and_clear()
                if full_audio is not None and len(full_audio) > 3200 and sess.has_suspicious_errors_for_reconciliation():
                    full_tr = await anyio.to_thread.run_sync(asr.transcribe_array, full_audio)
                    sess.reconcile_with_full_transcription(list(full_tr.words))
            finally:
                sess.clear_audio_buffer()

            final_alerts = sess.collect_final_missing_alerts()
            report = sess.finalize_report()
            report_dict = report.to_dict()
            err_cnt = (
                report.counts["missing"]
                + report.counts["substituted"]
                + report.counts["extra"]
            )
            report_dict["similar_verse_slip"] = _detect_similar_verse_slip(
                sess.ayat,
                report.transcribed_text,
                report.score,
                err_cnt,
            )

        mean_lat = (
            round(sum(sess.chunk_latencies_ms) / len(sess.chunk_latencies_ms), 1)
            if sess.chunk_latencies_ms
            else 0.0
        )
        payload: dict[str, Any] = {
            "report": report_dict,
            "alerts": final_alerts,
            "surah_name_ar": sess.surah_name_ar,
            "transcription": {
                "raw_text": report.transcribed_text,
                "words": [],
                "mean_confidence": 0.0,
                "duration_seconds": round(sess.total_duration_seconds, 2),
                "chunk_count": len(sess.chunk_latencies_ms),
                "mean_chunk_latency_ms": mean_lat,
                "language": "ar",
            },
            "audio_deleted": True,
            "live_mode": True,
        }
        session_id = db.save_session(
            surah=sess.surah,
            surah_name_ar=sess.surah_name_ar,
            start_ayah=sess.start_ayah,
            end_ayah=sess.end_ayah,
            mode=sess.mode,
            score=report.score,
            counts=report.counts,
            duration_seconds=round(sess.total_duration_seconds, 2),
            raw_transcription=report.transcribed_text,
            result_payload=payload,
            saved_audio_path=None,
        )
        db.record_mistakes(
            surah=sess.surah,
            surah_name_ar=sess.surah_name_ar,
            word_diffs=report_dict["words"],
        )
        payload["session_id"] = session_id
        return payload

    # ---------- Mistakes Log & Drill Mode («أخطائي» & «تدرّب على أخطائي») ----------
    @app.get("/api/mistakes")
    def get_mistakes() -> dict[str, Any]:
        return _enrich_mistakes(db.list_mistakes_grouped())

    @app.get("/api/mistakes/drill")
    def get_mistakes_drill() -> dict[str, Any]:
        """Build a drill queue starting 3 words before each recurring mistake with text hidden."""
        grouped = db.list_mistakes_grouped()
        items: list[dict[str, Any]] = []
        lead_in = 3

        for g in grouped["groups"]:
            surah_num = g["surah"]
            ayah_num = g["ayah"]
            target_word = g["words"][0]
            w_idx = int(target_word["word_index_in_ayah"])

            if w_idx >= lead_in:
                start_a = ayah_num
                end_a = ayah_num
                offset = w_idx - lead_in
            elif ayah_num > 1:
                start_a = ayah_num - 1
                end_a = ayah_num
                prev_words = tokenize_reference_ayat(quran.get_ayat(surah_num, ayah_num - 1, ayah_num - 1))
                need_from_prev = lead_in - w_idx
                offset = max(0, len(prev_words) - need_from_prev)
            else:
                start_a = 1
                end_a = ayah_num
                offset = 0

            span_ayat = quran.get_ayat(surah_num, start_a, end_a)
            all_words = tokenize_reference_ayat(span_ayat)
            sliced = all_words[offset:] if offset < len(all_words) else all_words
            # Show up to 2 short lead-in cue words before the mistake so the user knows where to begin
            cue_len = min(2, max(0, (len(sliced) - 1)))
            if offset == 0 and w_idx == 0:
                cue_len = 0
            cue_text = " ".join(w.text for w in sliced[:cue_len]) if cue_len > 0 else ""

            items.append(
                {
                    "surah": surah_num,
                    "surah_name_ar": g["surah_name_ar"],
                    "target_ayah": ayah_num,
                    "start_ayah": start_a,
                    "end_ayah": end_a,
                    "start_word_offset": offset,
                    "mistake_count": g["total_count"],
                    "target_words": [w["expected_word"] for w in g["words"]],
                    "lead_in_cue": cue_text,
                }
            )

        return {"total": len(items), "items": items}

    @app.delete("/api/mistakes/{mistake_id}")
    def delete_mistake_item(mistake_id: int) -> dict[str, Any]:
        if not db.delete_mistake(mistake_id):
            raise HTTPException(status_code=404, detail="الخطأ غير موجود.")
        return {"deleted": True, "id": mistake_id}

    @app.delete("/api/mistakes")
    def clear_mistakes_all() -> dict[str, Any]:
        removed = db.clear_mistakes()
        return {"deleted_count": removed}

    @app.get("/api/history")
    def list_history(limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
        return {"sessions": db.list_sessions(limit=limit)}

    @app.get("/api/history/{session_id}")
    def get_history_item(session_id: int) -> dict[str, Any]:
        item = db.get_session(session_id)
        if item is None:
            raise HTTPException(status_code=404, detail="الجلسة غير موجودة.")
        return item

    @app.delete("/api/history/{session_id}")
    def delete_history_item(session_id: int) -> dict[str, Any]:
        deleted = db.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="الجلسة غير موجودة.")
        return {"deleted": True, "id": session_id}

    @app.delete("/api/history")
    def clear_history() -> dict[str, Any]:
        removed = db.clear_sessions()
        return {"deleted_count": removed}

    # ---------- Privacy: local data summary & full wipe ----------
    @app.get("/api/privacy/storage")
    def privacy_storage() -> dict[str, Any]:
        """Return local storage usage and record counts for the privacy panel."""
        return db.get_user_data_usage()

    @app.post("/api/privacy/wipe")
    def privacy_wipe() -> dict[str, Any]:
        """Erase history, mistakes, reports, progress, and saved recordings after confirmation."""
        return db.wipe_all_user_data()

    # ---------- Adhkar («الأذكار») & Daily Wird Endpoints ----------
    @app.get("/api/adhkar/categories")
    def adhkar_list_categories(day: Optional[str] = Query(None)) -> dict[str, Any]:
        try:
            return _build_adhkar_categories_payload(day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="تنسيق التاريخ غير صالح (YYYY-MM-DD).") from exc

    @app.get("/api/adhkar/wird")
    def adhkar_wird_status(day: Optional[str] = Query(None)) -> dict[str, Any]:
        try:
            return db.get_adhkar_wird_status(day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="تنسيق التاريخ غير صالح (YYYY-MM-DD).") from exc

    @app.get("/api/adhkar/category/{category_id}")
    def adhkar_get_category(
        category_id: str,
        day: Optional[str] = Query(None),
    ) -> dict[str, Any]:
        try:
            cat = adhkar.get_category(category_id)
            prog = db.get_adhkar_category_progress(category_id, day)
            wird = db.get_adhkar_wird_status(day)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="فئة الأذكار غير موجودة أو التاريخ غير صالح.") from exc
        return {
            "category": cat.detail_dict(),
            "progress": prog,
            "wird": wird,
        }

    @app.put("/api/adhkar/progress/{category_id}")
    def adhkar_save_progress(
        category_id: str,
        payload: AdhkarProgressPatch,
    ) -> dict[str, Any]:
        try:
            cat = adhkar.get_category(category_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="فئة الأذكار غير موجودة.") from exc

        clamped_counts: dict[str, int] = {}
        for it in cat.items:
            raw_v = payload.counts.get(str(it.index), 0)
            clamped_counts[str(it.index)] = max(0, min(it.count, int(raw_v)))

        completed = all(clamped_counts[str(it.index)] >= it.count for it in cat.items)
        safe_idx = max(0, min(cat.item_count - 1, int(payload.current_index)))

        try:
            saved = db.save_adhkar_progress(
                day_date=payload.day,
                category_id=category_id,
                current_index=safe_idx,
                counts=clamped_counts,
                completed=completed,
            )
            wird = db.get_adhkar_wird_status(saved["day_date"])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="تنسيق التاريخ غير صالح (YYYY-MM-DD).") from exc

        return {
            "progress": saved,
            "wird": wird,
        }

    @app.post("/api/adhkar/progress/{category_id}/reset")
    def adhkar_reset_progress(
        category_id: str,
        payload: Optional[AdhkarResetRequest] = None,
    ) -> dict[str, Any]:
        try:
            adhkar.get_category(category_id)
            day_val = payload.day if payload else None
            reset_state = db.reset_adhkar_progress(category_id, day_val)
            wird = db.get_adhkar_wird_status(reset_state["day_date"])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="فئة الأذكار أو التاريخ غير صالح.") from exc
        return {
            "progress": reset_state,
            "wird": wird,
        }

    # ---------- Quran Daily Wird, Mushaf Page & Khatmah Endpoints ----------
    @app.get("/api/quran/wird")
    def quran_wird_status(day: Optional[str] = Query(None)) -> dict[str, Any]:
        try:
            return _build_quran_wird_payload(day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="تنسيق التاريخ غير صالح (YYYY-MM-DD).") from exc

    @app.get("/api/quran/page/{page_number}")
    def quran_get_page(page_number: int) -> dict[str, Any]:
        try:
            return _build_quran_page_payload(page_number)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="رقم صفحة المصحف غير صالح.") from exc

    def _enrich_saved_item(item: dict[str, Any]) -> dict[str, Any]:
        surah_num = int(item["surah"])
        ayah_num = int(item["ayah"])
        out = dict(item)
        try:
            surah_obj = quran.get_surah(surah_num)
            ayat = quran.get_ayat(surah_num, ayah_num, ayah_num)
            page_num = quran.get_ayah_page(surah_num, ayah_num)
        except ValueError:
            return out
        out["surah_name_ar"] = surah_obj.name_ar
        out["ayah_text"] = ayat[0].text
        out["page"] = page_num
        return out

    def _build_quran_saved_payload() -> dict[str, Any]:
        raw = db.get_quran_saved()
        return {
            "favorites": [_enrich_saved_item(x) for x in raw["favorites"]],
            "notes": [_enrich_saved_item(x) for x in raw["notes"]],
        }

    @app.get("/api/quran/saved")
    def quran_get_saved() -> dict[str, Any]:
        return _build_quran_saved_payload()

    @app.post("/api/quran/favorite")
    def quran_set_favorite(req: QuranFavoriteRequest) -> dict[str, Any]:
        try:
            quran.get_ayat(req.surah, req.ayah, req.ayah)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="السورة أو الآية غير موجودة.") from exc
        is_fav = db.set_quran_favorite(req.surah, req.ayah, favorite=req.favorite)
        payload = _build_quran_saved_payload()
        payload["favorite"] = is_fav
        return payload

    @app.put("/api/quran/note")
    def quran_set_note(req: QuranNoteRequest) -> dict[str, Any]:
        try:
            quran.get_ayat(req.surah, req.ayah, req.ayah)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="السورة أو الآية غير موجودة.") from exc
        saved_note = db.set_quran_note(req.surah, req.ayah, req.note)
        payload = _build_quran_saved_payload()
        payload["note"] = saved_note
        return payload

    @app.delete("/api/quran/note/{surah}/{ayah}")
    def quran_delete_note(surah: int, ayah: int) -> dict[str, Any]:
        try:
            quran.get_ayat(surah, ayah, ayah)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="السورة أو الآية غير موجودة.") from exc
        db.set_quran_note(surah, ayah, "")
        return _build_quran_saved_payload()

    # ---------- QuranEnc Tafsir & English Meaning Endpoints (temporarily disabled) ----------
    tafsir_store = TafsirStore(cache_dir=db._db_path.parent)

    @app.get("/api/tafsir/status")
    def tafsir_status() -> dict[str, Any]:
        return tafsir_store.status()

    @app.get("/api/tafsir/{surah}/{ayah}")
    def tafsir_for_ayah(surah: int, ayah: int) -> dict[str, Any]:
        from tasmee3.tafsir import TAFSIR_UI_ENABLED

        if not TAFSIR_UI_ENABLED:
            raise HTTPException(
                status_code=404,
                detail="مكتبة التفسير معطّلة مؤقتاً في هذا الإصدار.",
            )
        try:
            ayat = quran.get_ayat(surah, ayah, ayah)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="السورة أو الآية غير موجودة.") from exc
        data = tafsir_store.get_ayah_tafsir(surah, ayah)
        data["ayah_text"] = ayat[0].text
        surah_info = quran.get_surah(surah)
        data["surah_name_ar"] = surah_info.name_ar
        return data

    # ---------- Desktop Update Check & Safe Self-Update ----------
    @app.get("/api/update/check")
    def desktop_update_check() -> dict[str, Any]:
        import json as _json
        import re as _re
        import urllib.request as _urlreq
        from tasmee3 import __version__ as cur_ver

        def _ver_tuple(v: str) -> tuple[int, ...]:
            return tuple(int(x) for x in _re.findall(r"\d+", str(v or "0")))

        latest_tag = ""
        release_url = "https://github.com/mobadawyx4/tasmee3-quran/releases/latest"
        try:
            req = _urlreq.Request(
                "https://api.github.com/repos/mobadawyx4/tasmee3-quran/releases/latest",
                headers={"Accept": "application/vnd.github+json", "User-Agent": f"Tasmee3/{cur_ver}"},
            )
            with _urlreq.urlopen(req, timeout=8) as resp:
                payload = _json.loads(resp.read().decode("utf-8"))
                latest_tag = str(payload.get("tag_name") or "").strip()
                release_url = str(payload.get("html_url") or release_url)
        except Exception:  # noqa: BLE001
            try:
                req = _urlreq.Request(release_url, headers={"User-Agent": f"Tasmee3/{cur_ver}"})
                with _urlreq.urlopen(req, timeout=8) as resp:
                    final_url = str(resp.geturl() or "")
                    m = _re.search(r"/releases/tag/(v?[\d.]+)", final_url, _re.I)
                    if m:
                        latest_tag = m.group(1)
                        release_url = final_url
            except Exception as exc:  # noqa: BLE001
                return {
                    "current_version": cur_ver,
                    "latest_version": None,
                    "update_available": False,
                    "error": "تعذر التحقق من التحديثات حالياً. تحقق من الاتصال بالإنترنت.",
                    "detail": str(exc),
                }

        latest_ver = latest_tag.lstrip("vV")
        has_update = bool(latest_ver) and _ver_tuple(latest_ver) > _ver_tuple(cur_ver)
        return {
            "current_version": cur_ver,
            "latest_version": latest_ver or cur_ver,
            "tag": latest_tag or f"v{cur_ver}",
            "update_available": has_update,
            "release_url": release_url,
            "can_auto_update": (Path(__file__).resolve().parent.parent.parent / ".git").exists(),
        }

    @app.post("/api/update/apply")
    def desktop_update_apply() -> dict[str, Any]:
        import subprocess as _sp
        import sys as _sys

        repo_root = Path(__file__).resolve().parent.parent.parent
        if not (repo_root / ".git").exists():
            return {
                "ok": False,
                "message": "التحديث التلقائي متاح لتثبيتات Git فقط. نزّل أحدث نسخة من صفحة الإصدارات.",
            }
        try:
            _sp.run(["git", "pull", "--ff-only", "origin", "main"], cwd=str(repo_root), check=True, capture_output=True, text=True, timeout=60)
            _sp.run([_sys.executable, "-m", "pip", "install", "-q", "-e", "."], cwd=str(repo_root), check=True, capture_output=True, text=True, timeout=120)
            return {
                "ok": True,
                "message": "تم التحديث بنجاح! أعد تشغيل التطبيق لتطبيق الإصدار الجديد.",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "message": f"تعذر التحديث التلقائي: {exc}. شغّل الأمر: git pull origin main && .venv/bin/pip install -e .",
            }

    @app.post("/api/quran/bookmark")
    def quran_save_bookmark(req: QuranBookmarkRequest) -> dict[str, Any]:
        if (req.surah is None) != (req.ayah is None):
            raise HTTPException(status_code=400, detail="يجب تحديد السورة والآية معاً.")
        try:
            if req.surah is not None and req.ayah is not None:
                quran.get_ayat(req.surah, req.ayah, req.ayah)
                actual_page = quran.get_ayah_page(req.surah, req.ayah)
                if actual_page != req.page:
                    raise HTTPException(
                        status_code=400,
                        detail="الآية المحددة لا تقع في صفحة المصحف المطلوبة.",
                    )
                surah_num, ayah_num = req.surah, req.ayah
            else:
                start, _ = quran.get_page_range(req.page)
                surah_num, ayah_num = start
            saved = db.set_quran_bookmark(req.page, surah_num, ayah_num)
            wird = _build_quran_wird_payload(req.day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="موضع التوقف أو التاريخ غير صالح.") from exc
        return {"bookmark": _enrich_quran_bookmark(saved), "wird": wird}

    @app.post("/api/quran/read")
    def quran_mark_page_read(req: QuranReadRequest) -> dict[str, Any]:
        try:
            db.mark_quran_page_read(req.page, req.day, read=req.read)
            if req.read:
                _advance_bookmark_after_read(req.page)
            return _build_quran_wird_payload(req.day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="رقم الصفحة أو التاريخ غير صالح.") from exc

    @app.post("/api/quran/complete")
    def quran_complete_day(req: QuranCompleteRequest) -> dict[str, Any]:
        try:
            if req.page is not None:
                db.mark_quran_page_read(req.page, req.day, read=True)
                _advance_bookmark_after_read(req.page)
            db.complete_quran_day(req.day)
            return _build_quran_wird_payload(req.day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="رقم الصفحة أو التاريخ غير صالح.") from exc

    @app.post("/api/quran/khatmah/new")
    def quran_start_new_khatmah(req: QuranKhatmahNewRequest) -> dict[str, Any]:
        if req.goal_days is not None and req.goal_days not in (30, 60, 90):
            raise HTTPException(status_code=400, detail="مدة الختمة يجب أن تكون 30 أو 60 أو 90 يوماً.")
        try:
            current = db.get_quran_wird_status(req.day)
            if not current["khatmah"]["completed"]:
                raise HTTPException(
                    status_code=409,
                    detail="أكمل الختمة الحالية أولاً ثم ابدأ ختمة جديدة.",
                )
            db.start_new_quran_khatmah(req.goal_days, req.day)
            if req.goal_days is not None:
                db.update_settings({"quran_khatmah_days": req.goal_days})
            return _build_quran_wird_payload(req.day)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="التاريخ غير صالح (YYYY-MM-DD).") from exc

    @app.get("/api/reciters")
    def get_reciters():
        """Return verified EveryAyah per-ayah reciters for the reciter picker."""
        from tasmee3.reciter import list_reciters

        return {"reciters": list_reciters()}

    @app.get("/api/listen")
    def listen_ayah(
        surah: int = Query(..., ge=1, le=114),
        ayah: int = Query(..., ge=1),
        reciter: Optional[str] = Query(None),
    ):
        """Stream or cache a single reference ayah MP3 on demand with LRU cap (never bundled)."""
        from tasmee3.reciter import (
            enforce_recitation_cache_lru,
            everyayah_url,
            resolve_reciter,
            touch_cache_file,
        )

        try:
            quran.get_ayat(surah, ayah, ayah)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="رقم السورة أو الآية غير صالح.") from exc

        rec_id = reciter or storage.get_settings().get("reciter", "alafasy")
        rec = resolve_reciter(rec_id)
        cache_root = get_recitation_cache_dir().parent
        cache_dir = cache_root / rec["folder"]
        cache_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{surah:03d}{ayah:03d}.mp3"
        cached_path = cache_dir / filename

        if cached_path.exists() and cached_path.stat().st_size >= 512:
            touch_cache_file(cached_path)
        else:
            url = everyayah_url(rec["id"], surah, ayah)
            try:
                import httpx

                with httpx.Client(follow_redirects=True, timeout=12.0) as client:
                    resp = client.get(url)
                    resp.raise_for_status()
                tmp_path = cached_path.with_suffix(".mp3.part")
                tmp_path.write_bytes(resp.content)
                tmp_path.replace(cached_path)
                enforce_recitation_cache_lru(cache_root)
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(
                    status_code=503,
                    detail="يحتاج الاستماع الأول لهذه الآية إلى اتصال بالإنترنت، وبعدها تُحفظ تلقائياً للعمل دون إنترنت.",
                ) from exc

        return FileResponse(str(cached_path), media_type="audio/mpeg", filename=filename)

    @app.get("/api/licenses/{filename}", include_in_schema=False)
    def get_license_file(filename: str):
        allowed = {
            "TasmeeEngine-NOTICE.txt",
            "TasmeeEngine-MODEL_LICENSE.md",
            "CC-BY-SA-4.0.txt",
            "ATTRIBUTION.md",
        }
        if filename not in allowed:
            raise HTTPException(status_code=404, detail="الملف غير موجود.")
        target = (
            (PACKAGE_DIR / "data" / "ATTRIBUTION.md")
            if filename == "ATTRIBUTION.md"
            else (GOLDEN_LICENSES_DIR / filename)
        )
        if not target.exists():
            raise HTTPException(status_code=404, detail="الملف غير موجود.")
        return PlainTextResponse(target.read_text(encoding="utf-8"))

    @app.post("/api/false-alarms")
    def create_false_alarm_report(body: FalseAlarmReportIn):
        """Save a local-only false-alarm report ('دي مش غلطة'). No audio leaves device."""
        report = storage.add_false_alarm_report(
            surah=body.surah,
            ayah=body.ayah,
            expected_word=body.expected_word,
            heard_phonemes=body.heard_phonemes,
            strictness_mode=body.strictness_mode,
            alert_sensitivity=body.alert_sensitivity,
            confidence=body.confidence,
        )
        return report

    @app.get("/api/false-alarms")
    def list_false_alarm_reports(limit: int = 200):
        """Return local false-alarm reports for one-tap export/share."""
        return {"reports": storage.list_false_alarm_reports(limit=limit)}

    @app.get("/api/false-alarms/exceptions")
    def list_false_alarm_exceptions(min_repeats: int = 3):
        """Return repeated false-alarm pairs for explicit user review/undo (never auto-applied)."""
        return {"exceptions": storage.list_reviewable_exceptions(min_repeats=min_repeats)}

    @app.delete("/api/false-alarms/exceptions")
    def delete_false_alarm_exception(expected_word: str, heard_phonemes: str):
        """Undo a reviewable false-alarm exception."""
        removed = storage.delete_false_alarm_exception(expected_word, heard_phonemes)
        return {"removed": removed}

    @app.post("/api/calibrate-mic")
    def calibrate_mic(body: MicCalibrationIn):
        """Compute per-device gain normalization and Arabic mic-level guidance."""
        target_rms_db = -20.0
        gain_db = max(-6.0, min(14.0, target_rms_db - body.rms_db))
        gain = round(float(10.0 ** (gain_db / 20.0)), 3)
        gain = max(0.5, min(4.0, gain))
        snr_db = round(body.rms_db - body.noise_floor_db, 1)

        if body.rms_db < -38.0:
            status = "too_quiet"
            guidance_ar = "الصوت منخفض جداً — قرّب الميكروفون أو ارفع صوتك قليلاً. تم رفع كسب الميكروفون تلقائياً."
        elif snr_db < 10.0 or body.noise_floor_db > -35.0:
            status = "noisy"
            guidance_ar = "يوجد ضوضاء محيطة مرتفعة — حاول التسميع في مكان أهدأ لتقليل الأخطاء الوهمية."
        elif body.peak_db > -1.0:
            status = "too_loud"
            guidance_ar = "الصوت مرتفع جداً وقد يحدث تشويش — أبعد الميكروفون قليلاً. تم خفض الكسب تلقائياً."
        else:
            status = "good"
            guidance_ar = "مستوى الميكروفون ممتاز ومناسب للتسميع الدقيق."

        storage.update_settings({"mic_gain": gain, "mic_calibrated": True})
        return {
            "status": status,
            "mic_gain": gain,
            "rms_db": round(body.rms_db, 1),
            "noise_floor_db": round(body.noise_floor_db, 1),
            "snr_db": snr_db,
            "guidance_ar": guidance_ar,
        }

    return app
