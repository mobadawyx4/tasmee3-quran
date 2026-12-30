"""Configuration, paths, and model constants for Tasmee3."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "tasmee3"
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
BUNDLED_DATA_DIR = PACKAGE_DIR / "data"

QURAN_UTHMANI_XML = BUNDLED_DATA_DIR / "quran-uthmani.xml"
QURAN_METADATA_XML = BUNDLED_DATA_DIR / "quran-data.xml"
ADHKAR_JSON = BUNDLED_DATA_DIR / "hisn-al-muslim.json"

# Golden Quran Tasmee Engine v0.8.1 (commit 893b2f7b7064dda9589653cbb3ae188a8e8b6853)
# Engine code: Unlicense (public domain). Model weights: CC BY-SA 4.0 (shipped unmodified).
GOLDEN_ENGINE_VERSION = "0.8.1"
GOLDEN_ENGINE_COMMIT = "893b2f7b7064dda9589653cbb3ae188a8e8b6853"
GOLDEN_WORD_SPANS_JSON = BUNDLED_DATA_DIR / "word_spans.json"
GOLDEN_TOKENS_TXT = BUNDLED_DATA_DIR / "tokens.txt"
GOLDEN_LICENSES_DIR = BUNDLED_DATA_DIR / "licenses"
GOLDEN_LEAD_SILENCE_SECONDS = 1.0

MODEL_NAME = "Tasmee model by Golden Quran (v0.8.1, CC BY-SA 4.0)"
MODEL_FILENAME = "model.tsm"
MODEL_SHA256 = "5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c"
MODEL_SIZE_BYTES = 24_594_952
MODEL_URLS = (
    f"https://github.com/Golden-Quran/tasmee-engine/raw/{GOLDEN_ENGINE_COMMIT}/Sources/TasmeeEngine/Model/tasmee/model.tsm",
    f"https://raw.githubusercontent.com/Golden-Quran/tasmee-engine/{GOLDEN_ENGINE_VERSION}/Sources/TasmeeEngine/Model/tasmee/model.tsm",
)

# Confidence threshold below which mismatched ASR words are flagged as
# "uncertain — listen again" (yellow) instead of a certain mistake (red).
DEFAULT_UNCERTAIN_THRESHOLD = 0.55

# Audio settings required by Golden Tasmee Engine (16 kHz mono PCM)
AUDIO_SAMPLE_RATE = 16_000
AUDIO_CHANNELS = 1

# Server defaults
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def get_cache_dir() -> Path:
    """Return local cache directory for downloaded models."""
    override = os.environ.get("TASMEE3_MODEL_DIR")
    if override:
        path = Path(override).expanduser().resolve()
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        path = base / APP_NAME / "models"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        path = base / APP_NAME / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_data_dir() -> Path:
    """Return local data directory for SQLite session history and settings."""
    override = os.environ.get("TASMEE3_DATA_DIR")
    if override:
        path = Path(override).expanduser().resolve()
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        path = base / APP_NAME / "data"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_bundled_tasmee_model_path() -> Path | None:
    """Return the model.tsm path bundled inside the installed `tasmee` wheel, if available."""
    try:
        import tasmee  # type: ignore[import-untyped]

        candidate = Path(tasmee._data("model.tsm", "Sources", "TasmeeEngine", "Model", "tasmee"))
        if candidate.exists() and candidate.stat().st_size == MODEL_SIZE_BYTES:
            return candidate
    except Exception:  # noqa: BLE001
        pass
    return None


def get_model_path() -> Path:
    """Return the local path where model.tsm is stored (prefers cache, falls back to bundled wheel)."""
    cache_path = get_cache_dir() / MODEL_FILENAME
    if cache_path.exists() and cache_path.stat().st_size == MODEL_SIZE_BYTES:
        return cache_path
    if not os.environ.get("TASMEE3_MODEL_DIR"):
        bundled = get_bundled_tasmee_model_path()
        if bundled is not None:
            return bundled
    return cache_path


def get_db_path() -> Path:
    """Return the full local path to the SQLite database."""
    return get_data_dir() / "history.db"


def get_saved_recordings_dir() -> Path:
    """Return directory for recordings explicitly saved by the user."""
    path = get_data_dir() / "saved_recordings"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_recitation_cache_dir() -> Path:
    """Return local cache directory for on-demand single-ayah reference audio."""
    path = get_cache_dir().parent / "recitations" / "Husary_128kbps"
    path.mkdir(parents=True, exist_ok=True)
    return path
