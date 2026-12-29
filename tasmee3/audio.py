"""Audio decoding, 16 kHz mono float32 normalization, and safe temp-file handling."""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Optional

import numpy as np

from tasmee3.config import AUDIO_CHANNELS, AUDIO_SAMPLE_RATE


class AudioProcessingError(RuntimeError):
    """Raised when input audio cannot be decoded or converted to 16 kHz mono PCM."""


def is_ffmpeg_available() -> bool:
    """Return True if ffmpeg is available on PATH."""
    return shutil.which("ffmpeg") is not None


def _read_pcm16_wav(path: Path) -> Optional[np.ndarray]:
    """Read a 16 kHz mono 16-bit PCM WAV file directly without ffmpeg.

    Returns float32 array in [-1.0, 1.0], or None if WAV format differs and needs resampling.
    """
    try:
        with wave.open(str(path), "rb") as wf:
            if (
                wf.getnchannels() == AUDIO_CHANNELS
                and wf.getsampwidth() == 2
                and wf.getframerate() == AUDIO_SAMPLE_RATE
                and wf.getcomptype() == "NONE"
            ):
                raw = wf.readframes(wf.getnframes())
                if not raw:
                    return np.zeros(0, dtype=np.float32)
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                return samples
    except (wave.Error, EOFError, OSError):
        return None
    return None


def load_audio_float32(audio_path: Path) -> np.ndarray:
    """Load any supported audio file as 16 kHz mono float32 numpy array in [-1.0, 1.0].

    Fast path: reads 16 kHz mono 16-bit PCM WAV directly in pure Python (no ffmpeg needed).
    Fallback: invokes ffmpeg to decode MP3/WebM/OGG/M4A/arbitrary WAV into 16 kHz mono PCM.
    """
    if not audio_path.exists():
        raise AudioProcessingError(f"Audio file not found: {audio_path}")

    direct = _read_pcm16_wav(audio_path)
    if direct is not None:
        return direct

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioProcessingError(
            "Input audio is not 16 kHz mono 16-bit PCM WAV and ffmpeg is not installed."
        )

    cmd = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(audio_path),
        "-ac",
        str(AUDIO_CHANNELS),
        "-ar",
        str(AUDIO_SAMPLE_RATE),
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, check=False, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise AudioProcessingError("Audio decoding timed out after 60 seconds.") from exc
    if proc.returncode != 0:
        err_msg = proc.stderr.decode("utf-8", errors="replace").strip()
        raise AudioProcessingError(f"ffmpeg failed to decode audio: {err_msg}")

    if not proc.stdout:
        return np.zeros(0, dtype=np.float32)

    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _read_pcm16_wav_bytes(raw_bytes: bytes) -> Optional[np.ndarray]:
    """Read 16 kHz mono 16-bit PCM WAV bytes directly without touching disk."""
    if len(raw_bytes) < 44 or raw_bytes[:4] != b"RIFF" or raw_bytes[8:12] != b"WAVE":
        return None
    try:
        with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
            if (
                wf.getnchannels() == AUDIO_CHANNELS
                and wf.getsampwidth() == 2
                and wf.getframerate() == AUDIO_SAMPLE_RATE
                and wf.getcomptype() == "NONE"
            ):
                raw = wf.readframes(wf.getnframes())
                if not raw:
                    return np.zeros(0, dtype=np.float32)
                return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    except (wave.Error, EOFError, OSError, ValueError):
        return None
    return None


def load_audio_bytes_float32(raw_bytes: bytes, suffix: str = ".wav") -> np.ndarray:
    """Decode raw uploaded audio bytes; fast-path in-memory WAV, else temp file + ffmpeg."""
    if not raw_bytes:
        raise AudioProcessingError("Received empty audio payload.")

    direct = _read_pcm16_wav_bytes(raw_bytes)
    if direct is not None:
        return direct

    safe_suffix = suffix if suffix.startswith(".") else f".{suffix}"
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix="tasmee3_", suffix=safe_suffix, delete=False
        ) as tmp:
            tmp.write(raw_bytes)
            tmp_path = Path(tmp.name)
        return load_audio_float32(tmp_path)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
