"""In-browser Python runtime for Same3 (سمع) / Tasmee3.

Runs inside Pyodide on Android and iOS (via the Capacitor WebView). It wraps
the existing FastAPI application unchanged, bridges ASR calls to the native
whisper.cpp Capacitor plugin, and exposes a tiny ASGI bridge to JavaScript.

The JavaScript bootstrap (static/mobile/bootstrap.js) is responsible for:
  * writing ``/pyodide/app.zip`` into Pyodide's virtual filesystem,
  * restoring ``/data/history.db`` before ``mobile_init()`` is called,
  * calling ``mobile_handle_request()`` for every ``/api/*`` request,
  * persisting ``/data/history.db`` back to IndexedDB after mutations.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import io
import json
import os
import pathlib
import struct
import sys
import traceback
import types
import zipfile

# Optional globals set by bootstrap.js (kept for compatibility with early builds).
try:
    APPZIP  # type: ignore[name-defined]
except NameError:
    APPZIP = None
try:
    RESTORE_DB_B64  # type: ignore[name-defined]
except NameError:
    RESTORE_DB_B64 = ""

# Request per-call globals populated by bootstrap.js before mobile_handle_request().
_MOBILE_REQ_META = "{}"
_MOBILE_REQ_BODY_PATH = "/tmp/tasmee3_req_body"

_MOBILE_APP = None
_MOBILE_BRIDGE = None
_MOBILE_LOCK = None


def _log(msg: str) -> None:
    try:
        print(f"[tasmee3-mobile] {msg}")
    except Exception:
        pass


def _install_stubs() -> None:
    """Install lightweight stubs for native-only modules before importing app code."""
    if "tasmee3.api.app" in sys.modules:
        return

    pw = types.ModuleType("_pywhispercpp")

    def whisper_token_eot(ctx):
        return ctx.eot

    def whisper_full_n_segments(ctx):
        return len(ctx.segments)

    def whisper_full_n_tokens(ctx, seg_idx):
        return len(ctx.segments[seg_idx])

    def whisper_full_get_token_id(ctx, seg_idx, tok_idx):
        return ctx.segments[seg_idx][tok_idx][0]

    def whisper_full_get_token_p(ctx, seg_idx, tok_idx):
        return ctx.segments[seg_idx][tok_idx][1]

    def whisper_token_to_bytes(ctx, tok_id):
        return ctx.token_bytes.get(tok_id, b"")

    for fn in (
        whisper_token_eot,
        whisper_full_n_segments,
        whisper_full_n_tokens,
        whisper_full_get_token_id,
        whisper_full_get_token_p,
        whisper_token_to_bytes,
    ):
        setattr(pw, fn.__name__, fn)
    sys.modules["_pywhispercpp"] = pw

    pwm = types.ModuleType("pywhispercpp")
    pwm_model = types.ModuleType("pywhispercpp.model")

    class _UnavailableModel:  # pragma: no cover - never instantiated on mobile
        def __init__(self, *args, **kwargs):
            raise RuntimeError("Native whisper.cpp is provided by the Capacitor plugin on mobile.")

    pwm_model.Model = _UnavailableModel
    pwm.model = pwm_model
    pwm.Model = _UnavailableModel
    sys.modules["pywhispercpp"] = pwm
    sys.modules["pywhispercpp.model"] = pwm_model

    import anyio.to_thread

    async def _inline_run_sync(func, *args, abandon_on_cancel=False, limiter=None, **kwargs):
        result = func(*args, **kwargs)
        if inspect.isawaitable(result):
            result = await result
        return result

    anyio.to_thread.run_sync = _inline_run_sync


def _setup_environment() -> None:
    os.makedirs("/app", exist_ok=True)
    os.makedirs("/data", exist_ok=True)
    os.makedirs("/models", exist_ok=True)
    os.makedirs("/tmp", exist_ok=True)

    raw = b""
    if APPZIP is not None:
        try:
            raw = bytes(APPZIP)
        except Exception:
            raw = b""
    if not raw:
        for zip_path in ("/app.zip", "/pyodide/app.zip"):
            if not os.path.exists(zip_path):
                continue
            try:
                raw = pathlib.Path(zip_path).read_bytes()
                break
            except Exception as exc:  # noqa: BLE001
                _log(f"could not read {zip_path}: {exc}")

    if raw:
        # Only extract when /app does not contain the package yet.
        if not os.path.exists("/app/tasmee3/api/app.py"):
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                zf.extractall("/app")
    if "/app" not in sys.path:
        sys.path.insert(0, "/app")
    vendor = "/app/tasmee3/vendor"
    if vendor not in sys.path:
        sys.path.insert(0, vendor)
    os.environ["TASMEE3_DATA_DIR"] = "/data"
    os.environ["TASMEE3_MODEL_DIR"] = "/models"

    # Restore persisted SQLite database, if bootstrap passed one as base64.
    db_b64 = str(RESTORE_DB_B64 or "")
    if db_b64:
        try:
            db_bytes = base64.b64decode(db_b64)
            if db_bytes:
                pathlib.Path("/data/history.db").write_bytes(db_bytes)
        except Exception as exc:  # noqa: BLE001
            _log(f"could not restore database: {exc}")


class _FakeCtx:
    __slots__ = ("eot", "segments", "token_bytes")

    def __init__(self):
        self.eot = 1 << 30
        self.segments = [[]]
        self.token_bytes = {}


def _parse_native_tokens(blob: bytes):
    """Decode the binary token stream produced by the native whisper plugin.

    Format: repeated records of [float32 prob (little endian)][uint32 len][bytes].
    """
    ctx = _FakeCtx()
    seg = ctx.segments[0]
    pos = 0
    idx = 0
    n = len(blob)
    while pos + 8 <= n:
        (prob,) = struct.unpack_from("<f", blob, pos)
        pos += 4
        (length,) = struct.unpack_from("<I", blob, pos)
        pos += 4
        if length > n - pos:
            break
        tok_bytes = blob[pos : pos + length]
        pos += length
        if not tok_bytes:
            continue
        token_id = idx
        idx += 1
        ctx.token_bytes[token_id] = tok_bytes
        seg.append((token_id, float(prob)))
    return ctx


class _BridgeTranscriber:
    """Async transcriber that delegates whisper.cpp inference to the native plugin."""

    def __init__(self, lock: asyncio.Lock):
        self._lock = lock

    async def transcribe_array(self, audio):
        import numpy as np
        from tasmee3.asr import (
            AUDIO_SAMPLE_RATE,
            TranscribedWord,
            TranscriptionResult,
            _extract_words_from_ctx,
            split_audio_on_pauses,
        )

        if audio.ndim != 1:
            audio = audio.reshape(-1)
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        duration_sec = float(len(audio)) / float(AUDIO_SAMPLE_RATE)

        if len(audio) < int(AUDIO_SAMPLE_RATE * 0.15):
            return TranscriptionResult(
                raw_text="",
                words=(),
                mean_confidence=0.0,
                duration_seconds=duration_sec,
                chunk_count=0,
            )

        chunks = split_audio_on_pauses(audio, sr=AUDIO_SAMPLE_RATE)
        all_words: list[TranscribedWord] = []

        async with self._lock:
            for chunk in chunks:
                pcm = np.clip(np.round(chunk * 32768.0), -32768, 32767).astype("<i2")
                pcm_b64 = base64.b64encode(pcm.tobytes()).decode("ascii")
                raw_b64 = await _MOBILE_BRIDGE.decode_pcm(pcm_b64)
                if not raw_b64:
                    continue
                blob = base64.b64decode(raw_b64)
                ctx = _parse_native_tokens(blob)
                if ctx.segments[0]:
                    chunk_words = _extract_words_from_ctx(ctx)
                    if chunk_words:
                        all_words.extend(chunk_words)

        raw_text = " ".join(w.text for w in all_words)
        mean_conf = (
            sum(w.confidence for w in all_words) / len(all_words) if all_words else 0.0
        )
        return TranscriptionResult(
            raw_text=raw_text,
            words=tuple(all_words),
            mean_confidence=round(mean_conf, 4),
            duration_seconds=duration_sec,
            chunk_count=len(chunks),
        )


def _make_model_manager():
    from tasmee3.config import (
        MODEL_FILENAME,
        MODEL_NAME,
        MODEL_SIZE_BYTES,
    )

    class MobileModelManager:
        """The GGML model is bundled inside the native app, so it is always ready."""

        def __init__(self):
            self._model_path = pathlib.Path("/models") / MODEL_FILENAME

        @property
        def model_path(self):
            return self._model_path

        def get_status(self):
            return {
                "status": "ready",
                "model_name": MODEL_NAME,
                "filename": MODEL_FILENAME,
                "model_path": str(self._model_path),
                "downloaded_bytes": MODEL_SIZE_BYTES,
                "total_bytes": MODEL_SIZE_BYTES,
                "percent": 100.0,
                "sha256_verified": True,
                "error": None,
            }

        def is_ready(self, verify_checksum: bool = False):
            return True

        def start_background_download(self):
            return self.get_status()

    return MobileModelManager()


class _JsNativeBridge:
    """Thin awaitable wrapper around window.tasmee3Native.decodePcm."""

    async def decode_pcm(self, pcm_b64: str) -> str:
        import js

        scope = getattr(js, "window", None) or js
        bridge = getattr(scope, "tasmee3Native", None)
        if bridge is None:
            raise RuntimeError("Native speech recognition bridge is not available.")
        result = await getattr(bridge, "decodePcm")(pcm_b64)
        if result is None:
            return ""
        return str(result)


async def _invoke_asgi(
    method: str,
    path: str,
    query_string: str,
    headers_in,
    body_bytes: bytes,
) -> dict:
    method = (method or "GET").upper()
    path = path or "/"
    query_bytes = str(query_string or "").encode("utf-8")

    header_list: list[tuple[bytes, bytes]] = []
    has_host = False
    has_content_length = False
    for pair in headers_in or []:
        try:
            name = str(pair[0]).lower()
            value = str(pair[1])
        except Exception:
            continue
        if name in ("accept-encoding", "connection", "transfer-encoding"):
            continue
        if name == "host":
            has_host = True
        if name == "content-length":
            has_content_length = True
        header_list.append(
            (name.encode("latin-1", "ignore"), value.encode("latin-1", "ignore"))
        )
    if not has_host:
        header_list.append((b"host", b"localhost"))
    if not has_content_length and (body_bytes or method in ("POST", "PUT", "PATCH")):
        header_list.append((b"content-length", str(len(body_bytes)).encode("ascii")))

    raw_path = path.encode("utf-8")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": raw_path,
        "query_string": query_bytes,
        "headers": header_list,
        "client": ("127.0.0.1", 0),
        "server": ("localhost", 443),
        "root_path": "",
        "state": {},
    }

    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    out = {"status": 500, "headers": [], "body": bytearray()}

    async def send(message):
        mtype = message.get("type")
        if mtype == "http.response.start":
            out["status"] = int(message.get("status", 200))
            out["headers"] = [
                [
                    bytes(k).decode("latin-1", "ignore"),
                    bytes(v).decode("latin-1", "ignore"),
                ]
                for k, v in message.get("headers", [])
            ]
        elif mtype == "http.response.body":
            body = message.get("body", b"")
            if body:
                out["body"].extend(body)

    await _MOBILE_APP(scope, receive, send)
    return {
        "status": out["status"],
        "headers": out["headers"],
        "body": base64.b64encode(bytes(out["body"])).decode("ascii"),
    }


def init_mobile_sync() -> None:
    """Set up modules, environment, stubs, and the FastAPI app (sync part)."""
    global _MOBILE_APP, _MOBILE_BRIDGE, _MOBILE_LOCK
    if _MOBILE_APP is not None:
        return
    _install_stubs()
    _setup_environment()

    import anyio.to_thread  # noqa: F401
    from tasmee3.api.app import create_app
    from tasmee3.storage import LocalStorage

    _MOBILE_LOCK = asyncio.Lock()
    _MOBILE_BRIDGE = _JsNativeBridge()
    transcriber = _BridgeTranscriber(_MOBILE_LOCK)
    storage = LocalStorage(pathlib.Path("/data/history.db"))
    _MOBILE_APP = create_app(
        transcriber=transcriber,
        model_manager=_make_model_manager(),
        storage=storage,
    )
    _log("FastAPI app ready")


async def mobile_init() -> str:
    init_mobile_sync()
    return "ok"


async def mobile_handle_request() -> str:
    """Entry point called by bootstrap.js for every /api/* request.

    Reads ``_MOBILE_REQ_META`` (JSON string) and the request body from
    ``_MOBILE_REQ_BODY_PATH`` (if present), runs the ASGI app and returns a
    JSON envelope with base64-encoded response bytes.
    """
    if _MOBILE_APP is None:
        raise RuntimeError("mobile runtime is not initialized")

    try:
        meta = json.loads(_MOBILE_REQ_META or "{}")
    except Exception:
        meta = {}

    method = str(meta.get("method") or "GET").upper()
    path = str(meta.get("path") or "/")
    query_string = str(meta.get("query") or "")
    headers_in = meta.get("headers") or []

    body_bytes = b""
    try:
        body_path_value = str(meta.get("body_path") or _MOBILE_REQ_BODY_PATH)
        if body_path_value:
            body_path = pathlib.Path(body_path_value)
            if body_path.exists():
                body_bytes = body_path.read_bytes()
    except Exception:
        body_bytes = b""

    try:
        envelope = await _invoke_asgi(method, path, query_string, headers_in, body_bytes)
    except Exception as exc:  # noqa: BLE001
        try:
            import js

            js.console.error(
                "[tasmee3-mobile] API error:",
                str(exc),
                traceback.format_exc(),
            )
        except Exception:
            pass
        payload = json.dumps(
            {"detail": "حدث خطأ داخلي أثناء معالجة الطلب. حاول مجدداً."},
            ensure_ascii=False,
        ).encode("utf-8")
        envelope = {
            "status": 500,
            "headers": [["content-type", "application/json; charset=utf-8"]],
            "body": base64.b64encode(payload).decode("ascii"),
        }
    return json.dumps(envelope)


async def mobile_call_api(
    method: str,
    path: str,
    query_string: str,
    headers_json: str,
    body_b64: str,
) -> str:
    """Direct helper kept for debugging / Node-side tests."""
    if _MOBILE_APP is None:
        raise RuntimeError("mobile runtime is not initialized")
    try:
        headers_in = json.loads(headers_json or "[]")
    except Exception:
        headers_in = []
    body_bytes = b""
    if body_b64:
        try:
            body_bytes = base64.b64decode(body_b64)
        except Exception:
            body_bytes = b""
    envelope = await _invoke_asgi(method, path, query_string, headers_in, body_bytes)
    return json.dumps(envelope)


def mobile_export_db_b64() -> str:
    """Export the SQLite database as base64 (diagnostics/fallback persistence)."""
    try:
        path = pathlib.Path("/data/history.db")
        if not path.exists():
            return ""
        return base64.b64encode(path.read_bytes()).decode("ascii")
    except Exception as exc:  # noqa: BLE001
        _log(f"export db failed: {exc}")
        return ""


def mobile_restore_db_b64(b64: str) -> None:
    """Replace the database file with persisted bytes (used before init)."""
    try:
        if not b64:
            return
        data = base64.b64decode(b64)
        if data:
            pathlib.Path("/data").mkdir(parents=True, exist_ok=True)
            pathlib.Path("/data/history.db").write_bytes(data)
    except Exception as exc:  # noqa: BLE001
        _log(f"restore db failed: {exc}")
