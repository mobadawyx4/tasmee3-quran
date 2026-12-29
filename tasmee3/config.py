"""Configuration, paths, and model constants for Tasmee3."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "tasmee3"
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
BUNDLED_DATA_DIR = PROJECT_ROOT / "data"

QURAN_UTHMANI_XML = BUNDLED_DATA_DIR / "quran-uthmani.xml"
QURAN_METADATA_XML = BUNDLED_DATA_DIR / "quran-data.xml"
ADHKAR_JSON = BUNDLED_DATA_DIR / "hisn-al-muslim.json"

# Model metadata: GGML q8_0 conversion of tarteel-ai/whisper-base-ar-quran (Apache-2.0)
MODEL_NAME = "tarteel-ai/whisper-base-ar-quran (GGML q8_0)"
MODEL_FILENAME = "ggml-whisper-base-ar-quran-q8_0.bin"
MODEL_SHA256 = "72194195f7d280adebec57acf2c6e01e209484322ec1cec21c275a3c0b1e3d77"
MODEL_SIZE_BYTES = 81_768_585
MODEL_URLS = (
    "https://huggingface.co/lebiggy/whisper-base-ar-quran-ggml/resolve/main/ggml-whisper-base-ar-quran-q8_0.bin",
    "https://huggingface.co/usamaeltmsah/quran-whisper-base-ggml/resolve/main/ggml-quran-base-q8_0.bin",
)

# Confidence threshold below which mismatched ASR words are flagged as
# "uncertain — listen again" (yellow) instead of a certain mistake (red).
DEFAULT_UNCERTAIN_THRESHOLD = 0.55

# Audio settings required by whisper.cpp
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


def get_model_path() -> Path:
    """Return the full local path where the GGML model file is stored."""
    return get_cache_dir() / MODEL_FILENAME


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
